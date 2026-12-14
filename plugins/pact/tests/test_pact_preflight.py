import json
import os
import re
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "preflighting-pacts" / "scripts" / "preflight.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
PLANTED = FIXTURES / "planted-pacts"
CLEAN = FIXTURES / "clean-pacts"
ANSWERS = PLANTED / "ANSWERS.md"

_KEY_LINE = re.compile(r"^- (\S+):(\d+)\s+(\S+)\s+—")
# The fake token planted in the fixture: it must never reach a report.
PLANTED_TOKEN = "Zx9Qe7Lm2Rt5Vb8Nc4Kd1Hs6"


def run(root: Path, *args):
    return subprocess.run([sys.executable, str(SCRIPT), str(root), *args], capture_output=True, text=True)


def rows_of(r):
    return {row["check"]: row for row in json.loads(r.stdout)["rows"]}


def findings(r, rule):
    return [(f["path"], f["line"]) for f in rows_of(r)[rule]["findings"]]


def interaction(desc="a request for user 1", states=None, path="/users", body=None, rules=None,
                req_headers=None, resp_headers=None):
    it = {"description": desc, "request": {"method": "GET", "path": path}, "response": {"status": 200},
          "type": "Synchronous/HTTP"}
    if states is not None:
        it["providerStates"] = states
    if req_headers is not None:
        it["request"]["headers"] = req_headers
    if body is not None:
        it["response"]["body"] = {"content": body, "contentType": "application/json", "encoded": False}
    if resp_headers is not None:
        it["response"]["headers"] = resp_headers
    if rules is not None:
        it["response"]["matchingRules"] = {"body": {p: {"combine": "AND", "matchers": [{"match": "type"}]} for p in rules}}
    return it


def write_pact(root: Path, items, spec=True, name="web-users-api.json"):
    doc = {"consumer": {"name": "web"}, "provider": {"name": "users-api"}, "interactions": items}
    if spec:
        doc["metadata"] = {"pactSpecification": {"version": "4.0"}}
    (root / "pacts").mkdir(parents=True, exist_ok=True)
    (root / "pacts" / name).write_text(json.dumps(doc, indent=2))
    return root


def write_file(root: Path, rel: str, text: str):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return root


STATE = [{"name": "the user exists", "params": {"id": 1}}]


# --------------------------------------------------------------------------
# The answer key is the contract, both directions
# --------------------------------------------------------------------------


def test_every_planted_defect_is_reported_and_nothing_else():
    r = run(PLANTED, "--json", "--tests", "contract")
    assert r.returncode == 2, r.stdout + r.stderr
    seen = set()
    for row in json.loads(r.stdout)["rows"]:
        for f in row["findings"]:
            seen.add((f["path"], f["line"], f["rule"]))
    expected = set()
    for line in ANSWERS.read_text().splitlines():
        m = _KEY_LINE.match(line)
        if m:
            expected.add((m.group(1), int(m.group(2)), m.group(3)))
    assert len(expected) == 13, f"parsed {len(expected)} entries from {ANSWERS}"
    assert not expected - seen, f"planted defects never reported: {sorted(expected - seen)}"
    assert not seen - expected, f"false positives: {sorted(seen - expected)}"


def test_clean_fixture_has_no_finding_and_exits_zero():
    r = run(CLEAN, "--json", "--tests", "contract")
    assert r.returncode == 0, r.stdout + r.stderr
    doc = json.loads(r.stdout)
    assert doc["ok"] is True
    for row in doc["rows"]:
        assert row["status"] == "pass", row


def test_text_table_names_every_rule_and_the_summary():
    r = run(PLANTED, "--tests", "contract")
    assert r.returncode == 2
    for rule in ("parse", "pact-spec-missing", "pact-duplicate-description", "pact-volatile-literal",
                 "pact-no-matching-rules", "pact-id-path-without-state", "pact-secret-shaped-value",
                 "pact-stale-interaction", "ci-publish-without-version", "ci-deploy-without-can-i-deploy",
                 "ci-verify-publish-outside-ci"):
        assert re.search(rf"^{re.escape(rule)}\s", r.stdout, re.M), rule
    assert "preflight: 3 blocking, 10 review, 0 skipped" in r.stdout


# --------------------------------------------------------------------------
# One test per rule: a minimal repository that trips it, and the near miss
# that must not
# --------------------------------------------------------------------------


def test_pact_spec_missing(tmp_path):
    write_pact(tmp_path / "a", [interaction(states=STATE)], spec=False)
    write_pact(tmp_path / "b", [interaction(states=STATE)], spec=True)
    a, b = run(tmp_path / "a", "--json"), run(tmp_path / "b", "--json")
    assert findings(a, "pact-spec-missing") == [("pacts/web-users-api.json", 1)]
    assert a.returncode == 2  # blocking
    assert findings(b, "pact-spec-missing") == [] and b.returncode == 0


def test_pact_duplicate_description_needs_same_states(tmp_path):
    same = [interaction("a request", states=STATE), interaction("a request", states=STATE)]
    differ = [interaction("a request", states=STATE),
              interaction("a request", states=[{"name": "the user exists", "params": {"id": 2}}])]
    a = run(write_pact(tmp_path / "a", same), "--json")
    b = run(write_pact(tmp_path / "b", differ), "--json")
    assert len(findings(a, "pact-duplicate-description")) == 1 and a.returncode == 2
    assert findings(b, "pact-duplicate-description") == []


def test_pact_volatile_literal_uuid_datetime_epoch_unless_covered(tmp_path):
    body = {"ref": "3f2b8c1e-9d4a-4e7b-8c2f-1a2b3c4d5e6f", "at": "2026-12-14T10:00:00Z", "ts": 1765700000,
            "ms": 1765700000000, "id": 123, "items": [{"at": "2026-12-14T10:00:00Z"}]}
    a = run(write_pact(tmp_path / "a", [interaction(states=STATE, body=body, rules=["$.id"])]), "--json")
    assert len(findings(a, "pact-volatile-literal")) == 5
    covered = ["$.ref", "$['at']", "$.ts", "$.ms", "$.items[*].at"]
    b = run(write_pact(tmp_path / "b", [interaction(states=STATE, body=body, rules=covered)]), "--json")
    assert findings(b, "pact-volatile-literal") == []
    c = run(write_pact(tmp_path / "c", [interaction(states=STATE, body=body, rules=["$"])]), "--json")
    assert findings(c, "pact-volatile-literal") == []  # an ancestor rule covers its children


def test_pact_no_matching_rules(tmp_path):
    a = run(write_pact(tmp_path / "a", [interaction(states=STATE, body={"id": 1})]), "--json")
    b = run(write_pact(tmp_path / "b", [interaction(states=STATE, body={"id": 1}, rules=["$.id"])]), "--json")
    c = run(write_pact(tmp_path / "c", [interaction(states=STATE, body={})]), "--json")
    assert len(findings(a, "pact-no-matching-rules")) == 1
    assert findings(b, "pact-no-matching-rules") == []
    assert findings(c, "pact-no-matching-rules") == []  # no fields, nothing to match


def test_pact_no_matching_rules_reads_v2_flat_rules(tmp_path):
    it = {"description": "d", "providerState": "s", "request": {"method": "GET", "path": "/users"},
          "response": {"status": 200, "body": {"id": 1}, "matchingRules": {"$.body.id": {"match": "type"}}}}
    root = tmp_path / "v2"
    (root / "pacts").mkdir(parents=True)
    (root / "pacts" / "p.json").write_text(json.dumps({"consumer": {"name": "a"}, "provider": {"name": "b"},
                                                       "interactions": [it],
                                                       "metadata": {"pactSpecification": {"version": "2.0.0"}}}))
    r = run(root, "--json")
    assert findings(r, "pact-no-matching-rules") == [] and findings(r, "pact-id-path-without-state") == []


def test_pact_id_path_without_state(tmp_path):
    a = run(write_pact(tmp_path / "a", [interaction(path="/users/7")]), "--json")
    u = run(write_pact(tmp_path / "u", [interaction(path="/users/3f2b8c1e-9d4a-4e7b-8c2f-1a2b3c4d5e6f")]), "--json")
    b = run(write_pact(tmp_path / "b", [interaction(path="/users/7", states=STATE)]), "--json")
    c = run(write_pact(tmp_path / "c", [interaction(path="/users")]), "--json")
    assert len(findings(a, "pact-id-path-without-state")) == 1
    assert len(findings(u, "pact-id-path-without-state")) == 1
    assert findings(b, "pact-id-path-without-state") == [] and findings(c, "pact-id-path-without-state") == []


def test_pact_secret_shaped_value_is_blocking_and_never_printed(tmp_path):
    token = "Qw3Er5Ty7Ui9Op1As2Df4Gh6"
    key = "AKIA" + "ABCDEFGHIJKLMNOP"  # an access-key-id shape, split so no scanner reads it as one
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.c2lnbmF0dXJlLXZhbHVl"
    items = [interaction("a", states=STATE, req_headers={"Authorization": ["Bearer " + token]}),
             interaction("b", states=STATE, body={"apiKey": key}, rules=["$"]),
             interaction("c", states=STATE, resp_headers={"X-Session": [jwt]})]
    root = write_pact(tmp_path / "a", items)
    r, t = run(root, "--json"), run(root)
    assert len(findings(r, "pact-secret-shaped-value")) == 3 and r.returncode == 2
    for out in (r.stdout + r.stderr, t.stdout + t.stderr):
        for value in (token, key, jwt):
            assert value not in out


def test_pact_secret_shaped_value_ignores_placeholders_uuids_and_prose(tmp_path):
    items = [interaction("a", states=STATE, req_headers={"Authorization": ["Bearer test-token"]}),
             interaction("b", states=STATE, body={"ref": "3f2b8c1e-9d4a-4e7b-8c2f-1a2b3c4d5e6f",
                                                  "note": "A long sentence With Capitals and digits 1234567890 in it"},
                         rules=["$"])]
    r = run(write_pact(tmp_path / "a", items), "--json")
    assert findings(r, "pact-secret-shaped-value") == [] and r.returncode == 0


def test_planted_token_never_reaches_either_report():
    for args in (("--json", "--tests", "contract"), ("--tests", "contract")):
        r = run(PLANTED, *args)
        assert PLANTED_TOKEN not in r.stdout + r.stderr
        assert "a request for a deleted user" not in r.stdout  # no description text either


def test_pact_stale_interaction_only_with_tests_dir(tmp_path):
    root = write_pact(tmp_path / "a", [interaction("a request for user 1", states=STATE),
                                       interaction("an old request", states=STATE)])
    write_file(root, "tests/test_users.py", 'pact.upon_receiving("a request for user 1")\n')
    without = run(root, "--json")
    assert rows_of(without)["pact-stale-interaction"]["status"] == "skip"
    with_dir = run(root, "--json", "--tests", "tests")
    assert len(findings(with_dir, "pact-stale-interaction")) == 1
    missing = run(root, "--json", "--tests", "nowhere")
    assert rows_of(missing)["pact-stale-interaction"]["status"] == "skip"


WF_HEAD = "name: c\non: push\npermissions:\n  contents: read\njobs:\n"


def test_ci_publish_without_version(tmp_path):
    bad = WF_HEAD + "  pub:\n    runs-on: ubuntu-latest\n    steps:\n      - run: pact-broker publish pacts --consumer-app-version 1.0.0 --branch main\n"
    nobranch = WF_HEAD + "  pub:\n    runs-on: ubuntu-latest\n    steps:\n      - run: pact-broker-cli publish pacts --consumer-app-version ${{ github.sha }}\n"
    good = WF_HEAD + ("  pub:\n    runs-on: ubuntu-latest\n    steps:\n      - name: publish\n"
                      "        run: pact-broker-cli publish pacts --consumer-app-version ${{ github.sha }} --branch ${{ github.ref_name }}\n")
    a = run(write_file(tmp_path / "a", ".github/workflows/c.yml", bad), "--json")
    n = run(write_file(tmp_path / "n", ".github/workflows/c.yml", nobranch), "--json")
    g = run(write_file(tmp_path / "g", ".github/workflows/c.yml", good), "--json")
    assert findings(a, "ci-publish-without-version") == [(".github/workflows/c.yml", 9)]
    assert len(findings(n, "ci-publish-without-version")) == 1
    assert findings(g, "ci-publish-without-version") == []


def test_ci_deploy_without_can_i_deploy(tmp_path):
    verify = "  verify:\n    runs-on: ubuntu-latest\n    steps:\n      - run: pytest tests/pact\n"
    bad = WF_HEAD + verify + "  deploy:\n    needs: verify\n    runs-on: ubuntu-latest\n    steps:\n      # can-i-deploy\n      - run: ./deploy.sh\n"
    via_needs = WF_HEAD + verify + ("  gate:\n    needs: verify\n    runs-on: ubuntu-latest\n    steps:\n"
                                    "      - run: pact-broker-cli can-i-deploy --pacticipant a --version x --to-environment p\n"
                                    "  deploy:\n    needs: [gate]\n    runs-on: ubuntu-latest\n    steps:\n      - run: ./deploy.sh\n")
    unrelated = "name: c\non: push\njobs:\n  deploy:\n    runs-on: ubuntu-latest\n    steps:\n      - run: ./deploy.sh\n"
    a = run(write_file(tmp_path / "a", ".github/workflows/c.yml", bad), "--json")
    b = run(write_file(tmp_path / "b", ".github/workflows/c.yml", via_needs), "--json")
    c = run(write_file(write_pact(tmp_path / "c", [interaction(states=STATE)]), ".github/workflows/c.yml", unrelated), "--json")
    assert findings(a, "ci-deploy-without-can-i-deploy") == [(".github/workflows/c.yml", 10)]
    assert findings(b, "ci-deploy-without-can-i-deploy") == []
    assert findings(c, "ci-deploy-without-can-i-deploy") == []  # a workflow that never touches pacts


def test_ci_verify_publish_outside_ci(tmp_path):
    bad_py = "v = Verifier('p')\nv.set_publish_options(version='1', branch='main')\n"
    good_py = "import os\nif os.getenv('CI'):\n    v.set_publish_options(version=os.environ['GITHUB_SHA'], branch='main')\n"
    bad_ts = "const o = {\n  publishVerificationResult: true,\n};\n"
    good_ts = "const o = { publishVerificationResult: process.env.CI === 'true' };\n"
    root = tmp_path / "r"
    write_file(root, "tests/bad_verify.py", bad_py)
    write_file(root, "tests/good_verify.py", good_py)
    write_file(root, "web/bad.verify.ts", bad_ts)
    write_file(root, "web/good.verify.ts", good_ts)
    r = run(root, "--json")
    assert sorted(findings(r, "ci-verify-publish-outside-ci")) == [("tests/bad_verify.py", 2), ("web/bad.verify.ts", 2)]


# --------------------------------------------------------------------------
# Failing closed, and nothing to check
# --------------------------------------------------------------------------


def test_unparseable_pact_is_a_review_row_not_a_pass(tmp_path):
    root = write_file(tmp_path / "r", "pacts/p.json", '{"consumer": {"name": "a"}, "provider": {"name": "b"}, "interactions": [\n')
    r = run(root, "--json")
    parse = rows_of(r)["parse"]
    assert parse["status"] == "fail" and parse["severity"] == "review"
    assert parse["findings"] == [{"path": "pacts/p.json", "line": 1, "rule": "parse-error"}]
    assert r.returncode == 0  # review, not blocking: the row is the signal


def test_wrong_shape_and_hostile_depth_are_parse_rows(tmp_path):
    root = write_file(tmp_path / "r", "pacts/shape.json", '{"consumer": {}, "provider": {}, "interactions": {"x": 1}}')
    deep = '{"consumer": {}, "provider": {}, "interactions": [' + "[" * 300 + "]" * 300 + "]}"
    write_file(root, "pacts/deep.json", deep)
    rules = {(f["path"], f["rule"]) for f in rows_of(run(root, "--json"))["parse"]["findings"]}
    assert rules == {("pacts/shape.json", "shape-error"), ("pacts/deep.json", "parse-error")}


def test_non_pact_json_is_ignored_even_when_unparseable(tmp_path):
    root = write_file(tmp_path / "r", "tsconfig.json", '{\n  // comment\n  "compilerOptions": {}\n}\n')
    write_file(root, "package.json", '{"name": "x"}')
    write_pact(root, [interaction(states=STATE)])
    r = run(root, "--json")
    assert rows_of(r)["parse"]["findings"] == [] and r.returncode == 0


def test_no_pact_files_exits_one(tmp_path):
    root = write_file(tmp_path / "r", "src/app.py", "print('hello')\n")
    write_file(root, ".github/workflows/ci.yml", "name: ci\non: push\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n      - run: pytest\n")
    r = run(root)
    assert r.returncode == 1 and "no pact files" in r.stderr and r.stdout == ""


def test_pruned_directories_are_not_read(tmp_path):
    write_pact(tmp_path / "r" / "node_modules" / "dep", [interaction(path="/users/7")], spec=False)
    r = run(tmp_path / "r")
    assert r.returncode == 1  # the only pact is under node_modules


def test_json_root_is_a_basename_and_rows_are_capped(tmp_path):
    items = [interaction(f"d{i}", path=f"/users/{i}") for i in range(25)]
    r = run(write_pact(tmp_path / "r", items), "--json")
    doc = json.loads(r.stdout)
    assert doc["root"] == "r"
    row = rows_of(r)["pact-id-path-without-state"]
    assert row["count"] == 25 and len(row["findings"]) == 20 and row["truncated"] == 5


# --------------------------------------------------------------------------
# Review round 1: each test pins a fail-open case and its false positive
# --------------------------------------------------------------------------


def _headers_pact(tmp_path, name, req=None, resp=None, body=None):
    it = interaction(states=STATE, req_headers=req, resp_headers=resp, body=body, rules=["$"] if body else None)
    return run(write_pact(tmp_path / name, [it]), "--json")


def test_secret_any_authorization_scheme_and_short_basic_are_blocking(tmp_path):
    cases = {
        "apikey": {"Authorization": ["ApiKey 0123456789abcdefABCDEF0123456789"]},
        "aws": {"Authorization": ["AWS4-HMAC-SHA256 Credential=AKIDQWERTY1234/20261214/us-east-1/s3/aws4_request, "
                                  "SignedHeaders=host, Signature=0f1e2d3c4b5a69788796a5b4c3d2e1f0"]},
        "basic": {"Authorization": ["Basic dXNlcjpwYXNz"]},
        "token": {"Authorization": ["Token q8Wz3Kp1Lm9Xv2Rt"]},
    }
    for name, req in cases.items():
        r = _headers_pact(tmp_path, name, req=req)
        assert len(findings(r, "pact-secret-shaped-value")) == 1, name
        assert r.returncode == 2, name


def test_secret_named_headers_cookies_and_prefixes_are_blocking(tmp_path):
    cases = {
        "xapikey": dict(req={"X-Api-Key": ["q8Wz3Kp1Lm9Xv2Rt7Yb4Nc6Hd0Fs5Ga"]}),
        "cookie": dict(resp={"Set-Cookie": ["session=q8Wz3Kp1Lm9Xv2Rt7Yb4Nc6Hd0Fs5Ga; Path=/; HttpOnly"]}),
        "prefix": dict(body={"note": "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"}),
    }
    for name, kw in cases.items():
        r = _headers_pact(tmp_path, name, **kw)
        assert len(findings(r, "pact-secret-shaped-value")) == 1, name


def test_secret_long_random_looking_non_credentials_are_not_findings(tmp_path):
    cases = {
        "location": dict(resp={"Location": ["/api/v1/users/AbCdEfGhIjKlMnOpQrStUvWxYz0123456"]}),
        "etag": dict(resp={"ETag": ["aGVsbG8gd29ybGQgdGhpcyBpcyBhIGJhc2U2NA=="]}),
        "camel": dict(body={"op": "getUserProfileByIdWithExtendedAttributes2"}),
        "csrf": dict(req={"X-Csrf-Token": ["a1b2c3d4e5f6g7h8i9j0kq8Wz3Kp1Lm9Xv2Rt"]}),
        "placeholder": dict(req={"Authorization": ["Bearer ${API_TOKEN}"]}),
        "basic-test": dict(req={"Authorization": ["Basic dGVzdDp0ZXN0"]}),  # test:test
        "short-key": dict(req={"X-Api-Key": ["dev-key-1"]}),
    }
    for name, kw in cases.items():
        r = _headers_pact(tmp_path, name, **kw)
        assert findings(r, "pact-secret-shaped-value") == [], name


def test_ci_publish_needs_sha_and_branch_on_the_step_itself(tmp_path):
    def wf(step, preamble=""):
        return ("name: ${{ github.sha }}\non: push\n" + preamble + "jobs:\n  pub:\n    runs-on: ubuntu-latest\n"
                "    env:\n      BRANCH: ${{ github.ref_name }}\n    steps:\n" + step)
    literal = "      - run: pact-broker publish pacts --consumer-app-version 1.0.0 --branch main\n"
    sha_literal_branch = "      - run: pact-broker publish pacts --consumer-app-version ${{ github.sha }} --branch main\n"
    auto = "      - run: pact-broker publish pacts --auto-detect-version-properties\n"
    docker_bad = ("      - run: >-\n          docker run --rm pactfoundation/pact-cli publish /pacts\n"
                  "          --consumer-app-version 1.0.0\n")
    docker_good = ("      - run: docker run --rm pactfoundation/pact-cli publish /pacts \\\n"
                   "          --consumer-app-version ${{ github.sha }} --branch ${{ github.ref_name }}\n")
    got = {}
    for name, step in (("literal", literal), ("shalit", sha_literal_branch), ("auto", auto),
                       ("dbad", docker_bad), ("dgood", docker_good)):
        got[name] = len(findings(run(write_file(tmp_path / name, ".github/workflows/c.yml", wf(step)), "--json"),
                                 "ci-publish-without-version"))
    assert got == {"literal": 1, "shalit": 1, "auto": 0, "dbad": 1, "dgood": 0}


def test_ci_deploy_gate_must_precede_and_be_able_to_fail(tmp_path):
    head = WF_HEAD + "  verify:\n    runs-on: ubuntu-latest\n    steps:\n      - run: pytest tests/pact\n"
    gate = "      - run: pact-broker can-i-deploy --pacticipant a --version x --to-environment p\n"
    cases = {
        "after": head + "  deploy:\n    runs-on: ubuntu-latest\n    steps:\n      - run: ./deploy.sh\n" + gate,
        "soft": head + "  deploy:\n    runs-on: ubuntu-latest\n    steps:\n      - continue-on-error: true\n"
                       "        run: pact-broker can-i-deploy --pacticipant a --version x --to-environment p\n"
                       "      - run: ./deploy.sh\n",
        "ship": head + "  ship-to-prod:\n    runs-on: ubuntu-latest\n    steps:\n      - run: ./go.sh\n",
        "env": head + "  rollout:\n    runs-on: ubuntu-latest\n    environment: production\n    steps:\n      - run: ./go.sh\n",
        "before": head + "  deploy:\n    runs-on: ubuntu-latest\n    steps:\n" + gate + "      - run: ./deploy.sh\n",
        "needs-soft-job": head + "  gate:\n    runs-on: ubuntu-latest\n    continue-on-error: true\n    steps:\n" + gate
                          + "  deploy:\n    needs: gate\n    runs-on: ubuntu-latest\n    steps:\n      - run: ./deploy.sh\n",
    }
    got = {name: len(findings(run(write_file(tmp_path / name, ".github/workflows/c.yml", text), "--json"),
                              "ci-deploy-without-can-i-deploy")) for name, text in cases.items()}
    assert got == {"after": 1, "soft": 1, "ship": 1, "env": 1, "before": 0, "needs-soft-job": 1}


def _rule(path_matchers):
    return {p: {"combine": "AND", "matchers": ms} for p, ms in path_matchers.items()}


def test_only_type_matchers_on_an_ancestor_cover_a_child(tmp_path):
    body = {"u": {"at": "2026-12-14T10:00:00Z"}}
    cases = {
        "regex-parent": ({"$.u": [{"match": "regex", "regex": ".*"}]}, 1),
        "regex-root": ({"$": [{"match": "regex", "regex": ".*"}]}, 1),
        "equality-at-path": ({"$.u.at": [{"match": "equality"}]}, 1),
        "type-parent": ({"$.u": [{"match": "type"}]}, 0),
        "type-root": ({"$": [{"match": "type"}]}, 0),
        "datetime-at-path": ({"$.u.at": [{"match": "datetime", "format": "yyyy-MM-dd'T'HH:mm:ssX"}]}, 0),
    }
    for name, (rules, want) in cases.items():
        it = interaction(states=STATE, body=body)
        it["response"]["matchingRules"] = {"body": _rule(rules)}
        r = run(write_pact(tmp_path / name, [it]), "--json")
        assert len(findings(r, "pact-volatile-literal")) == want, name


def test_v3_message_rules_under_content_are_read(tmp_path):
    msg = {"description": "a user created event", "providerStates": [{"name": "a user is created"}],
           "contents": {"id": "3f2b8c1e-9d4a-4e7b-8c2f-1a2b3c4d5e6f"},
           "matchingRules": {"content": {"$.id": {"combine": "AND", "matchers": [{"match": "regex", "regex": "^[0-9a-f-]{36}$"}]}}}}
    root = write_file(tmp_path / "r", "pacts/m.json", json.dumps({
        "consumer": {"name": "a"}, "provider": {"name": "b"}, "messages": [msg],
        "metadata": {"pactSpecification": {"version": "3.0.0"}}}))
    r = run(root, "--json")
    assert findings(r, "pact-volatile-literal") == [] and findings(r, "pact-no-matching-rules") == []
    msg["matchingRules"] = {"content": {}}
    r2 = run(write_file(tmp_path / "s", "pacts/m.json", json.dumps({
        "consumer": {"name": "a"}, "provider": {"name": "b"}, "messages": [msg],
        "metadata": {"pactSpecification": {"version": "3.0.0"}}})), "--json")
    assert len(findings(r2, "pact-volatile-literal")) == 1


def test_ci_publish_guard_is_tied_to_the_publish_itself(tmp_path):
    cases = {
        "ts-unrelated-ci-read.verify.ts": ("const o = {\n  timeout: process.env.CI ? 60 : 5,\n  provider: 'p',\n"
                                           "  publishVerificationResult: true,\n};\n", 1),
        "ts-sibling-if.verify.ts": ("function opts() {\n  if (process.env.CI) {\n    timeout = 60;\n  }\n"
                                    "  return { publishVerificationResult: true };\n}\n", 1),
        "ts-quoted-key.verify.ts": ("const o = { 'publishVerificationResult': true };\n", 1),
        "ts-negated.verify.ts": ("const o = { publishVerificationResult: !process.env.CI };\n", 1),
        "ts-ternary.verify.ts": ("const o = { ...(process.env.CI ? { publishVerificationResult: true } : {}) };\n", 0),
        "ts-if-block.verify.ts": ("if (process.env.CI) {\n  opts = {\n    publishVerificationResult: true,\n  };\n}\n", 0),
        "py_negated.py": ("import os\nif not os.environ.get('CI'):\n    v.set_publish_options(version='1', branch='b')\n", 1),
        "py_in_environ.py": ("import os\nif 'CI' in os.environ:\n    v.set_publish_options(version='1', branch='b')\n", 0),
        "py_else.py": ("import os\nif os.getenv('CI'):\n    pass\nelse:\n    v.set_publish_options(version='1', branch='b')\n", 1),
        "py_same_line.py": ("import os\nif os.getenv('GITHUB_ACTIONS'): v.set_publish_options(version='1', branch='b')\n", 0),
    }
    for name, (text, want) in cases.items():
        root = write_file(tmp_path / name.replace(".", "_"), "src/" + name, text)
        r = run(root, "--json")
        assert len(findings(r, "ci-verify-publish-outside-ci")) == want, name


def test_id_path_version_segments_are_not_record_ids(tmp_path):
    cases = {"/api/2/users": 0, "/v2/users": 0, "/2/users": 0, "/users/7": 1, "/v2/users/7": 1, "/api/2/users/7": 1}
    for i, (path, want) in enumerate(cases.items()):
        r = run(write_pact(tmp_path / str(i), [interaction(path=path)]), "--json")
        assert len(findings(r, "pact-id-path-without-state")) == want, path


def test_stale_compares_unescaped_literals_with_no_length_floor(tmp_path):
    root = write_pact(tmp_path / "r", [
        interaction("list", states=STATE),                        # only inside a longer literal: stale
        interaction('a request for "Alice"', states=STATE),       # escaped in source: used
        interaction("a request for user 7", states=STATE),        # built by an f-string: used
        interaction("a request for user 8", states=STATE),        # built by a JS template: used
        interaction("it's here", states=STATE),                   # single-quoted with an escape: used
    ])
    write_file(root, "tests/test_a.py",
               '# don\'t be fooled by comments\nx = "a list of users"\n'
               'pact.upon_receiving("a request for \\"Alice\\"")\n'
               'pact.upon_receiving(f"a request for user {uid}")\n'
               "y = 'it\\'s here'\n")
    write_file(root, "web/a.test.ts", "pact.uponReceiving(`a request for user ${id}`);\n")
    r = run(root, "--json", "--tests", ".")
    lines = (root / "pacts" / "web-users-api.json").read_text().splitlines()
    list_line = next(i for i, l in enumerate(lines, 1) if '"description": "list"' in l) - 1
    assert findings(r, "pact-stale-interaction") == [("pacts/web-users-api.json", list_line)]


def test_non_regular_files_are_never_read(tmp_path):
    root = write_pact(tmp_path / "r", [interaction(states=STATE)])
    (root / ".github" / "workflows").mkdir(parents=True)
    os.mkfifo(root / ".github" / "workflows" / "x.yml")
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps({"consumer": {}, "provider": {}, "interactions": [interaction(path="/users/7")]}))
    (root / "pacts" / "link.json").symlink_to(outside)
    r = subprocess.run([sys.executable, str(SCRIPT), str(root), "--json"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr
    assert findings(r, "pact-id-path-without-state") == []  # the symlinked pact outside the root was not read
