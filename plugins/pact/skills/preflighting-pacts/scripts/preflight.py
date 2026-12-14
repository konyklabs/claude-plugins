#!/usr/bin/env python3
"""Deterministic preflight for Pact contract tests: the pact files a
repository holds, its GitHub Actions workflows and its test sources, checked
for the traps that pass a green run (duplicate descriptions the broker
de-duplicates, literals that change every run, secrets in a contract, a
deploy with no can-i-deploy, verification results published from a laptop).
Prints a bounded table: one row per rule, `path:line rule` findings only.

Usage:
    python3 preflight.py [REPO_ROOT] [--json] [--tests DIR]

Exit codes:
    0  no blocking finding
    2  at least one blocking finding
    1  nothing to check: no pact file, no workflow that mentions pacts and no
       source that publishes verification results under REPO_ROOT

Rules this script keeps:
- Standard library only, opens no sockets, runs no tool.
- Prints no file text beyond `path:line rule`: no description, no value, no
  exception message. Paths are sanitized and length-capped because they come
  from the scanned repository.
- A pact file is any `*.json` whose top level has `consumer`, `provider` and
  `interactions` or `messages`. A JSON file that looks like one (its first
  64 KiB name `"consumer"` and `"interactions"` or `"messages"`) and cannot be
  parsed, is too large, or has the wrong shape is a `parse` row with a fixed
  reason, severity review, never a pass.
- Line numbers come from a small position-tracking JSON reader: the line of
  the interaction or key, else 1.
- --json carries the same 20-per-rule cap as the table (plus a `truncated`
  count) and `root` as a basename only.
"""
from __future__ import annotations

import argparse
import base64
import bisect
import json
import os
import math
import re
import sys
from collections import namedtuple
from json.decoder import scanstring
from pathlib import Path

# Rows shown per rule, in text and in --json: enough to act on, small
# enough that a hostile repository cannot flood the reading model's context.
MAX_FINDINGS = 20
# Characters a path may keep in a report; anything else becomes `?`.
_PATH_OK = re.compile(r"[^A-Za-z0-9._/\-]")
# Longer than any real repository-relative path, short enough to cap a
# hostile file name.
_PATH_MAX = 200
# A real pact file is tens of kilobytes; a few megabytes is a generated
# suite of thousands of interactions. Larger is read as a hostile input.
MAX_JSON_BYTES = 5_000_000
# Test and workflow sources are rarely over 100 KiB; 1 MB bounds the read.
MAX_SOURCE_BYTES = 1_000_000
# How much of a JSON file is read to decide whether an unparseable file was
# meant to be a pact: the top-level keys sit at the start or the end, and a
# 64 KiB head holds them for every pact the real run wrote.
SNIFF_BYTES = 65_536
# Files visited per walk. A large monorepo has tens of thousands; past this
# the walk stops and says so in the parse row rather than run unbounded.
MAX_FILES = 50_000
# JSON nesting cap. Response bodies nest perhaps twenty levels; 200 leaves a
# wide margin and stays below Python's recursion limit of 1000 at two
# frames per level, so a hostile file is a parse row, not a RecursionError.
MAX_DEPTH = 200
# Directories never walked: dependencies, environments, caches, build output.
PRUNE = {".git", "node_modules", ".venv", "venv", "__pycache__", ".tox", ".nox", ".mypy_cache",
         ".pytest_cache", ".ruff_cache", "dist", "build", ".next", "coverage", "site-packages"}
SOURCE_SUFFIXES = (".py", ".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")

# Volatile literals. A UUID and an ISO date-time are what `uuid4()` and
# `now()` produce; a fixed one in a pact without a matcher pins the provider
# to that exact value.
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_ISO_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}")
# Epoch seconds from 1e9 (2001-09-09) to 4102444800 (2100-01-01); below
# 1e9 a number is an ordinary id or count far more often than a time.
EPOCH_S = (1_000_000_000, 4_102_444_800)
# The same window in milliseconds (JavaScript's Date.now()).
EPOCH_MS = (EPOCH_S[0] * 1000, EPOCH_S[1] * 1000)

# Secret-shaped values: blocking, so only high-confidence shapes. A long,
# random-looking value is NOT enough on its own (paths, ETags, identifiers
# and CSRF examples look like that and are not credentials).
#
# Tier 1: the credential in an Authorization header, whatever the scheme
# (Bearer, Basic, ApiKey, Token, AWS4-HMAC-SHA256 ...), unless it is an
# obvious placeholder.
_AUTH_HEADERS = {"authorization", "proxy-authorization"}
# Words and templates that mark a hand-written stand-in, not an issued value.
_PLACEHOLDER = re.compile(r"(test|example|dummy|fake|placeholder|changeme|change-me|redacted|sample|"
                          r"xxx|\*\*\*|<[^>]*>|\$\{[^}]*\}|\{\{[^}]*\}\}|^\$[A-Z_]+$)", re.I)
# A credential shorter than this is a stand-in (`abc`, `token1`); the
# shortest real one in common use, Basic `user:pass` in base64, is 12.
MIN_CREDENTIAL_LEN = 8
# Tier 2: a header whose name says it carries a credential, with a value
# that is long and random. CSRF and XSRF tokens are excluded: anti-forgery
# values, synthetic in a pact, not credentials.
_SECRET_HEADER = re.compile(r"(api[-_]?key|apikey|token|secret|session|private[-_]?key)", re.I)
_NOT_SECRET_HEADER = re.compile(r"(csrf|xsrf)", re.I)
_COOKIE_HEADERS = {"cookie", "set-cookie"}
_SECRET_COOKIE = re.compile(r"(session|sess|sid|token|auth|jwt)", re.I)
# Issued keys and session ids are 24 characters or more; hand-written
# examples are shorter.
MIN_RANDOM_LEN = 24
# Shannon entropy per character: random base62 of 24+ characters measures
# above 4; words, camelCase names and repeated patterns measure below 3.5.
MIN_ENTROPY_BITS = 3.5
# Tier 3, anywhere (headers and bodies): a JWT (header and payload both
# base64url JSON, `eyJ` is `{"`), and the documented fixed prefixes of
# issued keys: cloud access key ids, source-host personal and app tokens,
# live payment-API secret keys, chat-platform tokens, browser API keys,
# LLM API keys, and PEM private keys.
_JWT = re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")
_KEY_PREFIX = re.compile(
    r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Za-z0-9])"
    r"|\bgh[pousr]_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{22,}|\bglpat-[A-Za-z0-9_\-]{20,}"
    r"|\b[sr]k_live_[A-Za-z0-9]{16,}|\bxox[abposr]-[A-Za-z0-9\-]{10,}"
    r"|\bAIza[0-9A-Za-z_\-]{35}|\bsk-[A-Za-z0-9_\-]{32,}"
    r"|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")

# Path segments that name one record: a number or a UUID right after a
# collection name (`/users/7`). After a version marker (`/api/2/`, `/v2/`)
# or first in the path it is a version, not a record.
_NUMERIC = re.compile(r"^\d+$")
_COLLECTION = re.compile(r"^[A-Za-z][A-Za-z_\-]*$")
_VERSION_SEG = re.compile(r"^(?:v\d+(?:\.\d+)*|api|version|versions)$", re.I)

# CI markers. Publishing pacts: the Ruby and Rust broker CLIs and the
# pactflow action.
_PUBLISH = re.compile(r"(\bpact[-_]?broker(?:[-_]cli)?\b[^\n]*\bpublish\b|\bpact-cli\b[^\n]*\bpublish\b|publish-pact-files)", re.I)
# A version that is a commit SHA (a literal version is not).
_SHA_SOURCE = re.compile(r"(github\.sha\b|\bGITHUB_SHA\b|git\s+rev-parse\s+(?!--abbrev-ref)|pull_request\.head\.sha)")
# A branch read from the run, not a literal like `--branch main`.
_BRANCH_SOURCE = re.compile(r"(\bGITHUB_REF_NAME\b|\bGITHUB_HEAD_REF\b|github\.ref_name\b|github\.head_ref\b"
                            r"|pull_request\.head\.ref\b|git\s+rev-parse\s+--abbrev-ref|git\s+branch\s+--show-current)")
# The CLI reads the SHA and branch from the CI environment itself.
_AUTO_DETECT = re.compile(r"--auto-detect-version-properties\b")
_CAN_I_DEPLOY = re.compile(r"can-i-deploy", re.I)
# A gate that cannot stop anything: a step allowed to fail, or a dry run
# (which always exits 0).
_SOFT_GATE = re.compile(r"(^\s*(?:-\s+)?continue-on-error\s*:\s*true\b|--dry-run\b)", re.M | re.I)
# Job ids and names that mark a deploy: deploy, release, ship, promote,
# prod; plus a job with an `environment:` key.
_DEPLOY_LABEL = re.compile(r"(deploy|release|ship|promot|prod)", re.I)
# Steps that do the deploying. When none matches, the job's last step is
# taken to be the deploy.
_DEPLOY_STEP = re.compile(r"(deploy|release|ship|promote|kubectl\s+apply|helm\s+(?:upgrade|install)"
                          r"|(?:tofu|terraform)\s+apply|docker\s+push)", re.I)
# Text that names a deploy word without deploying.
_NOT_A_DEPLOY = re.compile(r"(can-i-deploy|record-deployment|record-release|record-undeployment)", re.I)
# A workflow that touches pacts at all.
_PACT_WORKFLOW = re.compile(r"(pact[-_]?broker|pactflow|can-i-deploy|pact_verifier|pact-provider-verifier|record-deployment|\bpacts?\b)", re.I)

# Publishing verification results from test source.
_PY_PUBLISH = re.compile(r"\bset_publish_options\s*\(")
_JS_PUBLISH = re.compile(r"['\"]?\bpublishVerificationResult['\"]?\s*:\s*(?P<expr>[^,}\n]+)")
_PUBLISH_RESULTS = re.compile(r"(\bset_publish_options\s*\(|\bpublishVerificationResult\b)")
# A literal that always publishes.
_ALWAYS = re.compile(r"^\s*(?:true|!0|!!1|!!true)\s*$")
# A CI read: CI or GITHUB_ACTIONS from the environment, in Python or Node.
_CI_READ = (r"(?:os\.environ\.get\(\s*['\"](?:CI|GITHUB_ACTIONS)['\"][^)]*\)"
            r"|os\.getenv\(\s*['\"](?:CI|GITHUB_ACTIONS)['\"][^)]*\)"
            r"|os\.environ\[\s*['\"](?:CI|GITHUB_ACTIONS)['\"]\s*\]"
            r"|['\"](?:CI|GITHUB_ACTIONS)['\"]\s+in\s+os\.environ"
            r"|process\.env\.(?:CI|GITHUB_ACTIONS)\b"
            r"|process\.env\[\s*['\"](?:CI|GITHUB_ACTIONS)['\"]\s*\])")
_CI_POS = re.compile(_CI_READ)
# The same read negated: `not`, `!`, `not in`, compared unequal to "true",
# equal to "false", or to None.
_CI_NEG = re.compile(r"(?:\bnot\s+\(?\s*|!\s*\(?\s*)" + _CI_READ
                     + r"|['\"](?:CI|GITHUB_ACTIONS)['\"]\s+not\s+in\s+os\.environ"
                     + r"|" + _CI_READ + r"\s*(?:!==?\s*['\"]true['\"]|===?\s*['\"](?:false|0)['\"]|is\s+None|==\s*None)")
# Block openers that end the search for an enclosing CI condition.
_IF_OPENER = re.compile(r"^\s*(?:\}\s*)?(?:if|elif|else\s+if)\b")
_ELSE_OPENER = re.compile(r"^\s*(?:\}\s*)?else\b(?!\s+if)")
_SCOPE_OPENER = re.compile(r"^\s*(?:async\s+)?(?:def|class|function|export\s+(?:async\s+)?function)\b")

Finding = namedtuple("Finding", "path line rule")

RULES = {
    "pact-spec-missing": "blocking",
    "pact-duplicate-description": "blocking",
    "pact-volatile-literal": "review",
    "pact-no-matching-rules": "review",
    "pact-id-path-without-state": "review",
    "pact-secret-shaped-value": "blocking",
    "pact-stale-interaction": "review",
    "ci-publish-without-version": "review",
    "ci-deploy-without-can-i-deploy": "review",
    "ci-verify-publish-outside-ci": "review",
}


def sanitize_path(name: object) -> str:
    out = _PATH_OK.sub("?", str(name))
    return out if len(out) <= _PATH_MAX else out[: _PATH_MAX - 1] + "…"


# --------------------------------------------------------------------------
# A JSON reader that keeps line numbers. Values are plain Python values;
# objects are LDict (with `line` and `key_lines`), arrays LList (with
# `line` and `item_lines`). Strings use the json module's own scanner.
# --------------------------------------------------------------------------


class LDict(dict):
    line = 1
    key_lines: dict = {}


class LList(list):
    line = 1
    item_lines: list = []


_WS = re.compile(r"[ \t\n\r]*")
_NUMBER = re.compile(r"-?(?:0|[1-9]\d*)(\.\d+)?([eE][-+]?\d+)?")


class _Reader:
    def __init__(self, text: str):
        self.s = text
        self.nl = [m.start() for m in re.finditer("\n", text)]

    def line(self, pos: int) -> int:
        return bisect.bisect_left(self.nl, pos) + 1

    def ws(self, pos: int) -> int:
        return _WS.match(self.s, pos).end()

    def value(self, pos: int, depth: int):
        if depth > MAX_DEPTH:
            raise ValueError("too deep")
        s = self.s
        pos = self.ws(pos)
        if pos >= len(s):
            raise ValueError("eof")
        c = s[pos]
        if c == "{":
            obj = LDict()
            obj.line = self.line(pos)
            obj.key_lines = {}
            pos = self.ws(pos + 1)
            if s.startswith("}", pos):
                return obj, pos + 1
            while True:
                if not s.startswith('"', pos):
                    raise ValueError("key")
                kline = self.line(pos)
                key, pos = scanstring(s, pos + 1, True)
                pos = self.ws(pos)
                if not s.startswith(":", pos):
                    raise ValueError("colon")
                val, pos = self.value(pos + 1, depth + 1)
                obj[key] = val
                obj.key_lines[key] = kline
                pos = self.ws(pos)
                if s.startswith(",", pos):
                    pos = self.ws(pos + 1)
                    continue
                if s.startswith("}", pos):
                    return obj, pos + 1
                raise ValueError("object")
        if c == "[":
            arr = LList()
            arr.line = self.line(pos)
            arr.item_lines = []
            pos = self.ws(pos + 1)
            if s.startswith("]", pos):
                return arr, pos + 1
            while True:
                arr.item_lines.append(self.line(self.ws(pos)))
                val, pos = self.value(pos, depth + 1)
                arr.append(val)
                pos = self.ws(pos)
                if s.startswith(",", pos):
                    pos += 1
                    continue
                if s.startswith("]", pos):
                    return arr, pos + 1
                raise ValueError("array")
        if c == '"':
            return scanstring(s, pos + 1, True)
        for lit, val in (("true", True), ("false", False), ("null", None)):
            if s.startswith(lit, pos):
                return val, pos + len(lit)
        m = _NUMBER.match(s, pos)
        if m and m.end() > pos:
            text = m.group(0)
            return (float(text) if (m.group(1) or m.group(2)) else int(text)), m.end()
        raise ValueError("value")


def read_json(text: str):
    r = _Reader(text)
    val, pos = r.value(0, 0)
    if r.ws(pos) != len(text):
        raise ValueError("trailing")
    return val


def _kl(obj, key, default=1) -> int:
    lines = getattr(obj, "key_lines", None) or {}
    return lines.get(key, getattr(obj, "line", default))


# --------------------------------------------------------------------------
# Walking the repository
# --------------------------------------------------------------------------


def walk(root: Path):
    """Regular files under root, pruned and capped; (files, truncated)."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in PRUNE)
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if not is_regular(p):
                continue
            out.append(p)
            if len(out) >= MAX_FILES:
                return out, True
    return out, False


def is_regular(p: Path) -> bool:
    """A regular file, not followed through a symlink: a FIFO or device
    would block a read, and a symlink can point outside the root."""
    try:
        return not p.is_symlink() and p.is_file()
    except OSError:
        return False


def _read_head(p: Path, n: int) -> str:
    with p.open("rb") as fh:
        return fh.read(n).decode("utf-8", errors="replace")


def _looks_like_pact(head: str) -> bool:
    return '"consumer"' in head and ('"interactions"' in head or '"messages"' in head)


def load_pacts(files: list, root: Path):
    """[(rel, doc)], [parse Finding]."""
    pacts, problems = [], []
    for p in files:
        if p.suffix != ".json":
            continue
        rel = sanitize_path(p.relative_to(root).as_posix())
        try:
            size = p.stat().st_size
            head = _read_head(p, SNIFF_BYTES)
        except OSError:
            continue
        # Only a file whose head names the pact keys is parsed: pact writers put
        # `consumer` and `interactions` first, and parsing every JSON file in a
        # large repository with a pure-Python reader is slow.
        if not _looks_like_pact(head):
            continue
        if size > MAX_JSON_BYTES:
            problems.append(Finding(rel, 1, "too-large"))
            continue
        try:
            doc = read_json(p.read_text(encoding="utf-8", errors="strict"))
        except Exception:  # noqa: BLE001 - any reader failure is a parse row, never a pass
            problems.append(Finding(rel, 1, "parse-error"))
            continue
        if not isinstance(doc, dict) or "consumer" not in doc or "provider" not in doc:
            continue
        if "interactions" not in doc and "messages" not in doc:
            continue
        items = doc.get("interactions", doc.get("messages"))
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            problems.append(Finding(rel, _kl(doc, "interactions" if "interactions" in doc else "messages"), "shape-error"))
            continue
        pacts.append((rel, doc))
    return pacts, problems


# --------------------------------------------------------------------------
# Pact rules
# --------------------------------------------------------------------------


def interactions(doc):
    key = "interactions" if "interactions" in doc else "messages"
    items = doc.get(key) or LList()
    lines = getattr(items, "item_lines", None) or []
    for i, it in enumerate(items):
        yield it, (lines[i] if i < len(lines) else 1)


def _states(it) -> tuple:
    """Provider states as a comparable value: names and params."""
    st = it.get("providerStates")
    if isinstance(st, list):
        out = []
        for s in st:
            if isinstance(s, dict):
                name = s.get("name", s.get("description"))
                out.append((json.dumps(name, sort_keys=True), json.dumps(s.get("params"), sort_keys=True)))
            else:
                out.append((json.dumps(s, sort_keys=True), "null"))
        return tuple(out)
    single = it.get("providerState")
    return ((json.dumps(single), "null"),) if single else ()


def _unwrap(body):
    """(content, line_owner, skip) for a V4 {content, contentType, encoded}
    wrapper or a V2/V3 raw body. Encoded (non-JSON) content is skipped."""
    if isinstance(body, dict) and "content" in body and ("contentType" in body or "encoded" in body):
        enc = body.get("encoded")
        if enc not in (None, False):
            return None, body, True
        return body.get("content"), body, False
    return body, None, False


def _values(node, segs, owner_line):
    """(segments, value, line) for every scalar under node."""
    if isinstance(node, dict):
        for k, v in node.items():
            line = _kl(node, k, owner_line)
            yield from _values(v, segs + [str(k)], line)
    elif isinstance(node, list):
        lines = getattr(node, "item_lines", None) or []
        for i, v in enumerate(node):
            yield from _values(v, segs + [str(i)], lines[i] if i < len(lines) else owner_line)
    else:
        yield segs, node, owner_line


_RULE_SEG = re.compile(r"""\.([^.\[\]]+)|\[\s*'([^']*)'\s*\]|\[\s*"([^"]*)"\s*\]|\[\s*(\d+|\*)\s*\]""")


def parse_rule_path(path: str):
    """`$.a[*].b` -> ['a', '*', 'b']; None if it is not a path."""
    if not isinstance(path, str) or not path.startswith("$"):
        return None
    out, pos = [], 1
    while pos < len(path):
        m = _RULE_SEG.match(path, pos)
        if not m:
            return None
        out.append(next(g for g in m.groups() if g is not None))
        pos = m.end()
    return out


def _matcher_kind(rule) -> str:
    """`type` when every matcher in the rule matches by type (the kind that
    cascades to children), `none` for no matcher or an equality matcher (an
    exact demand, no coverage), `other` for regex, datetime, integer ...
    V3/V4 rules hold a `matchers` list; V2 rules are one flat dict where
    `min`/`max` with no `match` mean type."""
    if not isinstance(rule, dict):
        return "none"
    ms = rule["matchers"] if isinstance(rule.get("matchers"), list) else [rule]
    kinds = []
    for m in ms:
        if not isinstance(m, dict):
            continue
        k = m.get("match")
        if k is None:
            k = "type" if ("min" in m or "max" in m) else ("regex" if "regex" in m else None)
        kinds.append(k)
    if not kinds or any(k in (None, "equality") for k in kinds):
        return "none"
    return "type" if all(k == "type" for k in kinds) else "other"


def body_rules(owner):
    """([(segments, kind)], has_any_body_rule) for a response or message.
    V4 and V3 HTTP keep `matchingRules.body`; V3 messages keep
    `matchingRules.content`; V2 keeps flat `$.body...` keys."""
    mr = owner.get("matchingRules") if isinstance(owner, dict) else None
    rules, any_rule = [], False
    if isinstance(mr, dict):
        for cat in ("body", "content"):
            if isinstance(mr.get(cat), dict):
                for k, v in mr[cat].items():
                    any_rule = True
                    rules.append((parse_rule_path(k), _matcher_kind(v)))
        for k, v in mr.items():
            if isinstance(k, str) and (k == "$.body" or k.startswith("$.body.") or k.startswith("$.body[")):
                any_rule = True
                rules.append((parse_rule_path("$" + k[len("$.body"):]), _matcher_kind(v)))
    return [(p, kind) for p, kind in rules if p is not None], any_rule


def _path_match(rp, segs) -> bool:
    return all(r == "*" or r == s for r, s in zip(rp, segs))


def covered(segs, rules) -> bool:
    """A rule covers a value when it sits at the value's own path (any
    matcher but equality), or on an ancestor path with a type matcher, the
    one kind that cascades to children. A regex or datetime matcher on a
    parent says nothing about a child."""
    for rp, kind in rules:
        if kind == "none" or len(rp) > len(segs) or not _path_match(rp, segs):
            continue
        if len(rp) == len(segs) or kind == "type":
            return True
    return False


def _volatile(v) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, str):
        return bool(_UUID.match(v) or _ISO_DATETIME.match(v))
    if isinstance(v, (int, float)):
        return EPOCH_S[0] <= v <= EPOCH_S[1] or EPOCH_MS[0] <= v <= EPOCH_MS[1]
    return False


def _entropy(s: str) -> float:
    counts = {}
    for c in s:
        counts[c] = counts.get(c, 0) + 1
    return -sum(n / len(s) * math.log2(n / len(s)) for n in counts.values())


def _random_value(v: str) -> bool:
    v = v.strip()
    return (len(v) >= MIN_RANDOM_LEN and not re.search(r"\s", v) and bool(re.search(r"\d", v))
            and bool(re.search(r"[A-Za-z]", v)) and _entropy(v) >= MIN_ENTROPY_BITS)


def _placeholder(cred: str) -> bool:
    cred = cred.strip()
    if len(cred) < MIN_CREDENTIAL_LEN or len(set(cred)) <= 2 or _PLACEHOLDER.search(cred):
        return True
    try:  # Basic carries base64 `user:password`; judge the decoded text too
        decoded = base64.b64decode(cred, validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return False
    return ":" in decoded and bool(_PLACEHOLDER.search(decoded))


def _anywhere_secret(v) -> bool:
    """Tier 3: shapes that are a credential wherever they appear."""
    return isinstance(v, str) and bool(_JWT.search(v) or _KEY_PREFIX.search(v))


def _header_value_secret(name: str, v: str) -> bool:
    lname = name.lower()
    if _anywhere_secret(v):
        return True
    if lname in _AUTH_HEADERS:
        parts = v.strip().split(None, 1)
        cred = parts[1] if len(parts) == 2 else (parts[0] if parts else "")
        return bool(cred) and not _placeholder(cred)
    if lname in _COOKIE_HEADERS:
        for pair in v.split(";"):
            k, _sep, val = pair.strip().partition("=")
            if _SECRET_COOKIE.search(k) and _random_value(val) and not _placeholder(val):
                return True
        return False
    if _SECRET_HEADER.search(lname) and not _NOT_SECRET_HEADER.search(lname):
        return _random_value(v) and not _placeholder(v)
    return False


def _header_secrets(headers, owner_line):
    """Lines of header values shaped like credentials."""
    if not isinstance(headers, dict):
        return []
    out = []
    for name, val in headers.items():
        vals = val if isinstance(val, list) else [val]
        if any(isinstance(v, str) and _header_value_secret(str(name), v) for v in vals):
            out.append(_kl(headers, name, owner_line))
    return out


def _parts(it, it_line):
    """The request and the response-like parts of one interaction:
    request: (dict or None); responses: [(owner, body, body_line, headers)]."""
    req = it.get("request") if isinstance(it.get("request"), dict) else None
    responses = []
    resp = it.get("response")
    if isinstance(resp, dict):
        responses.append((resp, resp.get("body"), _kl(resp, "body", it_line), resp.get("headers")))
    elif isinstance(resp, list):  # V4 synchronous message: response is a list of {contents, ...}
        for r in resp:
            if isinstance(r, dict):
                responses.append((r, r.get("contents"), _kl(r, "contents", it_line), r.get("metadata")))
    if "contents" in it:  # V3 message or V4 asynchronous message
        responses.append((it, it.get("contents"), _kl(it, "contents", it_line), it.get("metadata")))
    return req, responses


def check_pact(rel: str, doc) -> list:
    f = []
    md = doc.get("metadata")
    ps = md.get("pactSpecification") if isinstance(md, dict) else None
    if not (isinstance(ps, dict) and isinstance(ps.get("version"), str) and ps.get("version").strip()):
        f.append(Finding(rel, _kl(doc, "metadata", 1) if isinstance(md, dict) else 1, "pact-spec-missing"))
    seen = set()
    for it, line in interactions(doc):
        desc = it.get("description")
        key = (json.dumps(desc), _states(it))
        if key in seen:
            f.append(Finding(rel, line, "pact-duplicate-description"))
        seen.add(key)
        req, responses = _parts(it, line)
        # request path naming one record, with no state to create it
        if req is not None and isinstance(req.get("path"), str) and not _states(it):
            segs = [s for s in req["path"].split("?")[0].split("/") if s]
            if any((_NUMERIC.match(s) or _UUID.match(s)) and i > 0 and _COLLECTION.match(segs[i - 1])
                   and not _VERSION_SEG.match(segs[i - 1]) for i, s in enumerate(segs)):
                f.append(Finding(rel, _kl(req, "path", line), "pact-id-path-without-state"))
        # secrets: request headers and body, then every response-like part
        secret_lines = []
        if req is not None:
            secret_lines += _header_secrets(req.get("headers"), _kl(req, "headers", line))
            content, _owner, skip = _unwrap(req.get("body"))
            if not skip:
                secret_lines += [ln for _s, v, ln in _values(content, [], _kl(req, "body", line)) if _anywhere_secret(v)]
        for owner, body, body_line, headers in responses:
            secret_lines += _header_secrets(headers, _kl(owner, "headers", body_line))
            content, wrapper, skip = _unwrap(body)
            if skip:
                continue
            secret_lines += [ln for _s, v, ln in _values(content, [], body_line) if _anywhere_secret(v)]
            rule_paths, has_rules = body_rules(owner)
            if wrapper is not None and not has_rules:  # V4 message contents can carry their own rules
                rule_paths, has_rules = body_rules(wrapper)
            if isinstance(content, (dict, list)) and len(content) > 0 and not has_rules:
                f.append(Finding(rel, body_line, "pact-no-matching-rules"))
            for segs, v, ln in _values(content, [], body_line):
                if _volatile(v) and not covered(segs, rule_paths):
                    f.append(Finding(rel, ln, "pact-volatile-literal"))
        for ln in sorted(set(secret_lines)):
            f.append(Finding(rel, ln, "pact-secret-shaped-value"))
    return f


_ESCAPE = re.compile(r"\\(u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|.)", re.S)
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "b": "\b", "f": "\f", "v": "\v"}
# A literal longer than this is not a description; skipping it bounds the work.
MAX_LITERAL = 2000


def _unescape(raw: str) -> str:
    def one(m):
        e = m.group(1)
        if e[0] in "ux" and len(e) > 1:
            return chr(int(e[1:], 16))
        return _ESCAPES.get(e, e)
    return _ESCAPE.sub(one, raw)


def string_literals(text: str):
    """(value, template_regex or None) for each quoted literal in Python or
    JS/TS source, unescaped (raw strings kept raw). A one-line literal that
    hits a newline is not a literal (an apostrophe in a comment); triple
    quotes and backticks may span lines. f-strings and `${}` templates give
    a regex of their static text."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c not in "'\"`":
            i += 1
            continue
        j, prefix = i, ""
        while j > 0 and text[j - 1] in "rRbBuUfF" and len(prefix) < 2:
            prefix = text[j - 1] + prefix
            j -= 1
        if j > 0 and (text[j - 1].isalnum() or text[j - 1] == "_"):
            prefix = ""  # an identifier ending in r/f, not a prefix
        q = c * 3 if c != "`" and text.startswith(c * 3, i) else c
        k, buf, closed = i + len(q), [], False
        while k < n:
            if text[k] == "\\" and k + 1 < n:
                buf.append(text[k:k + 2])
                k += 2
                continue
            if text.startswith(q, k):
                closed = True
                break
            if text[k] == "\n" and len(q) == 1 and c != "`":
                break
            buf.append(text[k])
            k += 1
        if not closed:
            i += 1
            continue
        raw = "".join(buf)
        i = k + len(q)
        if len(raw) > MAX_LITERAL:
            continue
        val = raw if "r" in prefix.lower() else _unescape(raw)
        holes = None
        if "f" in prefix.lower():
            holes = re.compile(r"\{[^{}]*\}")
        elif c == "`" and "${" in val:
            holes = re.compile(r"\$\{[^}]*\}")
        tmpl = None
        if holes is not None:
            parts = holes.split(val)
            if any(p.strip() for p in parts):  # a template with no static text matches anything
                tmpl = re.compile(".*".join(re.escape(p) for p in parts), re.S)
        out.append((val, tmpl))
    return out


def check_stale(pacts: list, tests_dir: Path) -> list:
    files, _trunc = walk(tests_dir)
    exact, templates = set(), []
    for p in files:
        if p.suffix not in SOURCE_SUFFIXES:
            continue
        try:
            if p.stat().st_size > MAX_SOURCE_BYTES:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for val, tmpl in string_literals(text):
            if tmpl is None:
                exact.add(val)
            else:
                templates.append(tmpl)
    f = []
    for rel, doc in pacts:
        for it, line in interactions(doc):
            desc = it.get("description")
            if not isinstance(desc, str) or not desc or desc in exact:
                continue
            if any(t.fullmatch(desc) for t in templates):
                continue
            f.append(Finding(rel, line, "pact-stale-interaction"))
    return f


# --------------------------------------------------------------------------
# Workflow rules: a line scanner, not a YAML parser. Jobs are the keys one
# level under `jobs:`; steps are the `- ` items under a job's `steps:`.
# Comments are dropped first so a `# can-i-deploy` cannot satisfy a rule.
# --------------------------------------------------------------------------

_COMMENT = re.compile(r"(^|\s)#.*$")
_KEY = re.compile(r"^(\s*)([A-Za-z0-9_.\-]+)\s*:(.*)$")


def _indent(s: str) -> int:
    return len(s) - len(s.lstrip(" "))


def workflow_jobs(lines: list):
    """[(job_id, line_no, [(no, text)] job lines)] and the preamble text."""
    jobs_at = None
    for i, l in enumerate(lines):
        if re.match(r"^jobs\s*:", l):
            jobs_at = i
            break
    if jobs_at is None:
        return [], "\n".join(lines)
    preamble = "\n".join(lines[:jobs_at])
    body = [(i + 1, l) for i, l in enumerate(lines[jobs_at + 1:], start=jobs_at + 1) if l.strip()]
    if not body:
        return [], preamble
    job_indent = min(_indent(l) for _n, l in body)
    jobs = []
    for no, l in body:
        if _indent(l) == job_indent and _KEY.match(l):
            jobs.append([_KEY.match(l).group(2), no, []])
        elif jobs:
            jobs[-1][2].append((no, l))
        if _indent(l) == job_indent and _KEY.match(l):
            jobs[-1][2].append((no, l))  # the job's own line opens its header
    return [tuple(j) for j in jobs], preamble


def job_steps(job_lines: list):
    """(header text before steps:, [(line_no, step text)])."""
    header, steps = [], []
    steps_indent = None
    item_indent = None
    for no, l in job_lines:
        if steps_indent is None:
            m = _KEY.match(l)
            if m and m.group(2) == "steps":
                steps_indent = _indent(l)
                continue
            header.append(l)
            continue
        ind = _indent(l)
        if ind <= steps_indent and not l.lstrip().startswith("- "):
            steps_indent, item_indent = None, None  # left the steps block
            header.append(l)
            continue
        if l.lstrip().startswith("- ") and (item_indent is None or ind == item_indent):
            item_indent = ind
            steps.append([no, [l]])
        elif steps:
            steps[-1][1].append(l)
    return "\n".join(header), [(no, "\n".join(t)) for no, t in steps]


def _needs(header: str) -> list:
    m = re.search(r"^\s*needs\s*:\s*(.*)$", header, re.M)
    if not m:
        return []
    inline = m.group(1).strip()
    if inline:
        return [x.strip().strip("'\"") for x in inline.strip("[]").split(",") if x.strip()]
    after = header[m.end():].splitlines()
    out = []
    for l in after:
        mm = re.match(r"^\s*-\s*([A-Za-z0-9_\-]+)\s*$", l)
        if not mm:
            break
        out.append(mm.group(1))
    return out


def _join_continuations(text: str) -> str:
    """A shell line ending in `\\` continues on the next one."""
    return re.sub(r"\\\s*\n\s*", " ", text)


def _gate(step_text: str) -> bool:
    """A can-i-deploy step that can stop the job."""
    return bool(_CAN_I_DEPLOY.search(step_text)) and not _SOFT_GATE.search(step_text)


def check_workflow(rel: str, text: str):
    """(findings, pact_related)."""
    lines = [_COMMENT.sub("", l).rstrip() for l in text.splitlines()]
    clean = "\n".join(lines)
    related = bool(_PACT_WORKFLOW.search(clean))
    f = []
    if not related:
        return f, False
    jobs, _preamble = workflow_jobs(lines)
    by_id = {}
    for job_id, no, jl in jobs:
        header, steps = job_steps(jl)
        by_id[job_id] = (no, header, [(sno, _join_continuations(st)) for sno, st in steps])
    # Publishing: the SHA and a branch read from the run must be on the
    # publishing step itself (its run text, with keys or env), not anywhere
    # in the file; the CLI's auto-detect flag supplies both.
    for job_id, (no, header, steps) in by_id.items():
        for sno, stext in steps:
            if not _PUBLISH.search(stext) or _AUTO_DETECT.search(stext):
                continue
            if not (_SHA_SOURCE.search(stext) and _BRANCH_SOURCE.search(stext)):
                f.append(Finding(rel, sno, "ci-publish-without-version"))
    # Deploying: a gate that can fail must run before the deploy step, in
    # the same job or in a job the deploy job needs (directly or not).
    for job_id, (no, header, steps) in by_id.items():
        name = re.search(r"^\s*name\s*:\s*(.*)$", header, re.M)
        label = _NOT_A_DEPLOY.sub("", job_id + " " + (name.group(1) if name else ""))
        if not (_DEPLOY_LABEL.search(label) or re.search(r"^\s*environment\s*:", header, re.M)):
            continue
        if not steps:
            continue  # a reusable-workflow call: its steps are not here
        deploy_at = next((i for i, (_n, s) in enumerate(steps) if _DEPLOY_STEP.search(_NOT_A_DEPLOY.sub("", s))),
                         len(steps) - 1)
        ok = any(_gate(s) for _n, s in steps[:deploy_at])
        seen, todo = {job_id}, list(_needs(header))
        while todo and not ok:
            j = todo.pop()
            if j in seen or j not in by_id:
                continue
            seen.add(j)
            _n, h, st = by_id[j]
            if not re.search(r"^\s*continue-on-error\s*:\s*true\b", h, re.M) and any(_gate(s) for _m, s in st):
                ok = True
            todo.extend(_needs(h))
        if not ok:
            f.append(Finding(rel, no, "ci-deploy-without-can-i-deploy"))
    return f, True


def _ci_condition(text: str):
    """'neg', 'pos' or None for the CI reads in one condition."""
    if _CI_NEG.search(text):
        return "neg"
    if _CI_POS.search(text):
        return "pos"
    return None


def _enclosing_condition(lines: list, i: int):
    """Walk out through the blocks that enclose line i (by indentation) to
    the first `if` that reads CI; an `else`, a def/function/class or the
    top level ends the walk with no condition."""
    cur = _indent(lines[i].replace("\t", "    "))
    for j in range(i - 1, -1, -1):
        l = lines[j].replace("\t", "    ")
        s = l.strip()
        if not s or s.startswith(("#", "//")):
            continue
        ind = _indent(l)
        if ind >= cur:
            continue
        cur = ind
        if _ELSE_OPENER.match(l) or _SCOPE_OPENER.match(l):
            return None
        if _IF_OPENER.match(l):
            c = _ci_condition(l)
            if c:
                return c
        if ind == 0:
            return None
    return None


def check_source_publish(rel: str, text: str) -> list:
    """A publish of verification results is gated only by a CI condition on
    the publish itself: the expression given to publishVerificationResult,
    a conditional on the same line, or an `if` block enclosing it. A CI read
    elsewhere (a timeout, another option) does not count; a negated one
    publishes only outside CI."""
    lines = text.splitlines()
    f = []
    for i, l in enumerate(lines):
        m = _JS_PUBLISH.search(l)
        if m:
            expr = m.group("expr")
            cond = _ci_condition(expr)
            if cond is None and not _ALWAYS.match(expr):
                continue  # a variable: where it comes from is not visible here
            if cond is None:
                cond = _ci_condition(l[:m.start()]) if "?" in l[:m.start()] or "&&" in l[:m.start()] else None
            if cond is None:
                cond = _enclosing_condition(lines, i)
            if cond != "pos":
                f.append(Finding(rel, i + 1, "ci-verify-publish-outside-ci"))
            continue
        if _PY_PUBLISH.search(l):
            head = l[:_PY_PUBLISH.search(l).start()]
            tail = l[_PY_PUBLISH.search(l).end():]
            cond = _ci_condition(head) if re.search(r"\bif\b", head) else None
            if cond is None and re.search(r"\bif\b.*\belse\b", tail):
                cond = _ci_condition(tail)
            if cond is None:
                cond = _enclosing_condition(lines, i)
            if cond != "pos":
                f.append(Finding(rel, i + 1, "ci-verify-publish-outside-ci"))
    return f


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------


def render(rows: list) -> str:
    lines = [f"{'check':32} {'status':6} {'count':5} findings"]
    for r in rows:
        head = f"{r['check']:32} {r['status']:6} {r['count']:<5}"
        findings = r["findings"]
        shown = [f"{fx['path']}:{fx['line']} {fx['rule']}" for fx in findings[:MAX_FINDINGS]]
        extra = len(findings) - MAX_FINDINGS
        detail = ", ".join(shown)
        if extra > 0:
            detail = (detail + f", …+{extra}") if detail else f"…+{extra}"
        if not detail and r["status"] == "skip":
            detail = r.get("note", "")
        lines.append((head + detail).rstrip())
    blocking = sum(r["count"] for r in rows if r["severity"] == "blocking" and r["status"] == "fail")
    review = sum(r["count"] for r in rows if r["severity"] == "review" and r["status"] == "fail")
    skipped = sum(1 for r in rows if r["status"] == "skip")
    lines.append("")
    lines.append(f"preflight: {blocking} blocking, {review} review, {skipped} skipped")
    if blocking > 0:
        lines.append("exit 2: at least one blocking finding")
    return "\n".join(lines)


def _row(check, severity, findings, status=None, note=""):
    fs = [{"path": x.path, "line": x.line, "rule": x.rule} for x in findings]
    return {"check": check, "status": status or ("fail" if fs else "pass"), "severity": severity,
            "count": len(fs), "findings": fs, "note": note}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--tests", default=None, help="test source directory for pact-stale-interaction")
    args = ap.parse_args(argv)

    root = Path(args.root)
    if not root.is_dir():
        print("preflight: not a directory", file=sys.stderr)
        return 1
    files, truncated = walk(root)
    pacts, parse_problems = load_pacts(files, root)
    if truncated:
        parse_problems.append(Finding(".", 1, "walk-truncated"))

    found = []
    for rel, doc in pacts:
        try:
            found += check_pact(rel, doc)
        except Exception:  # noqa: BLE001 - a rule fault is a parse row, never a pass
            parse_problems.append(Finding(rel, 1, "check-error"))

    any_workflow = False
    wf_dir = root / ".github" / "workflows"
    if wf_dir.is_dir():
        for p in sorted(list(wf_dir.glob("*.yml")) + list(wf_dir.glob("*.yaml"))):
            rel = sanitize_path(p.relative_to(root).as_posix())
            if not is_regular(p):
                continue  # a FIFO, device or symlink: never read
            try:
                if p.stat().st_size > MAX_SOURCE_BYTES:
                    parse_problems.append(Finding(rel, 1, "too-large"))
                    continue
                wf, related = check_workflow(rel, p.read_text(encoding="utf-8", errors="replace"))
            except Exception:  # noqa: BLE001 - fail closed
                parse_problems.append(Finding(rel, 1, "parse-error"))
                continue
            found += wf
            any_workflow = any_workflow or related

    any_publish_source = False
    for p in files:
        if p.suffix not in SOURCE_SUFFIXES:
            continue
        try:
            if p.stat().st_size > MAX_SOURCE_BYTES:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if _PUBLISH_RESULTS.search(text):
            any_publish_source = True
            found += check_source_publish(sanitize_path(p.relative_to(root).as_posix()), text)

    if not pacts and not parse_problems and not any_workflow and not any_publish_source:
        print("preflight: no pact files, pact workflows or verification publishing found", file=sys.stderr)
        return 1

    stale_note = ""
    if args.tests is not None:
        tests_dir = Path(args.tests)
        if not tests_dir.is_absolute() and (root / args.tests).is_dir():
            tests_dir = root / args.tests  # relative to the repository root first, then the working directory
        if tests_dir.is_dir():
            found += check_stale(pacts, tests_dir)
        else:
            stale_note = "--tests directory not found"
    else:
        stale_note = "needs --tests DIR"

    rows = [_row("parse", "review", parse_problems)]
    for rule, sev in RULES.items():
        if rule == "pact-stale-interaction" and stale_note:
            rows.append(_row(rule, sev, [], status="skip", note=stale_note))
            continue
        rows.append(_row(rule, sev, [x for x in found if x.rule == rule]))

    ok = not any(r["status"] == "fail" and r["severity"] == "blocking" for r in rows)
    if args.json:
        capped = []
        for r in rows:
            r = dict(r)
            r["truncated"] = max(0, len(r["findings"]) - MAX_FINDINGS)
            r["findings"] = r["findings"][:MAX_FINDINGS]
            capped.append(r)
        # The basename only: an absolute path would leak the local layout.
        name = sanitize_path(root.resolve().name or ".")
        print(json.dumps({"ok": ok, "root": name, "rows": capped}, ensure_ascii=False))
    else:
        print(render(rows))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
