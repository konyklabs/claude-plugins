---
name: preflighting-pacts
description: Pact preflight: deterministic checks on a repository's pact files, workflows and test sources before a contract-test change is pushed. Flags duplicate interaction descriptions, a missing spec version, unmatched UUID or timestamp literals, secrets in a pact, id paths with no state, stale interactions, publish with no SHA or branch, deploy with no can-i-deploy, results published outside CI.
when_to_use: Before pushing pact tests or a pact workflow, when asked whether a pact file is sound, as the first step of a Pact review, or after a fix to re-run one check.
---

# Preflighting Pact contracts

One command, one table, and the table goes into the PR body.

```
python3 "${CLAUDE_PLUGIN_ROOT}/skills/preflighting-pacts/scripts/preflight.py" .                      # the repository root
python3 "${CLAUDE_PLUGIN_ROOT}/skills/preflighting-pacts/scripts/preflight.py" . --tests tests        # adds the stale check
python3 "${CLAUDE_PLUGIN_ROOT}/skills/preflighting-pacts/scripts/preflight.py" . --json              # for tooling
```

Run it after the consumer tests have written the pact files (they are
generated, rarely committed), so the files it reads are this run's.

Exit 0: nothing blocking. Exit 2: at least one blocking row. Exit 1:
nothing to check (no pact file, no workflow that mentions pacts, no source
that publishes verification results). The script is standard library only,
opens no sockets and runs no tool. It prints no file text: a finding is
`path:line rule`, never a description or a value.

## The rules

| rule | severity | what it means |
|---|---|---|
| `parse` | review | a JSON file whose first 64 KiB name `consumer` and `interactions` or `messages` and that cannot be read (`parse-error`, `too-large`, `shape-error`), or the walk stopped at its file cap (`walk-truncated`). Never a silent pass. Other JSON is not parsed; FIFOs, devices and symlinks are never read |
| `pact-spec-missing` | blocking | no `metadata.pactSpecification.version`: a verifier cannot tell which matching rules apply |
| `pact-duplicate-description` | blocking | two interactions with the same description and provider states: the broker de-duplicates on that pair and one is silently dropped |
| `pact-volatile-literal` | review | a response or message body value shaped like a UUID, an ISO date-time or an epoch number that no matcher covers: the provider must return that exact value, or the pact changes every run. Covered means a matcher at that path (not equality), or a type matcher on an ancestor (the one kind that cascades); a regex or datetime matcher on a parent does not cover a child. V3 messages' rules are read under `matchingRules.content` |
| `pact-no-matching-rules` | review | a body with fields and no body matching rules at all: every value is an exact-match demand on the provider |
| `pact-id-path-without-state` | review | a request path with a number or UUID right after a collection name (`/users/7`) and no provider state: verification passes only if that record happens to exist. After `api`, `vN` or `version`, or first in the path, a number is a version, not a record |
| `pact-secret-shaped-value` | blocking | high-confidence shapes only: an `Authorization` or `Proxy-Authorization` credential under any scheme (Bearer, Basic, ApiKey, Token, AWS4-HMAC-SHA256) that is not an obvious placeholder (`test`, `example`, `${VAR}`, under 8 characters); a long high-entropy value in a header named for a key, token, secret or session, or a session cookie (CSRF tokens excepted); a JWT or a documented key prefix anywhere. A long random-looking path, ETag or identifier is not a finding. The value is never printed |
| `pact-stale-interaction` | review | with `--tests DIR` only (relative to the root first): a description equal to no string literal under DIR (literals unescaped; f-strings and `${}` templates match on their static text), the leftover merge-on-write keeps. `skip` without the flag |
| `ci-publish-without-version` | review | a workflow step that publishes pacts (`pact-broker publish`, `pact-broker-cli publish`, `docker run ... pact-cli publish`, `publish-pact-files`) without the git SHA and a branch read from the run (`github.ref_name`, `GITHUB_HEAD_REF` ...) on the step itself; a literal version or `--branch main` is a finding; `--auto-detect-version-properties` satisfies both |
| `ci-deploy-without-can-i-deploy` | review | a pact-related workflow with a deploy job (id or name with deploy, release, ship, promote or prod, or an `environment:` key) and no `can-i-deploy` before its deploy step (the first step naming a deploy, else the last step) or in a job it `needs`; a gate with `continue-on-error: true` or `--dry-run` does not count |
| `ci-verify-publish-outside-ci` | review | a `set_publish_options(` or a `publishVerificationResult` (quoted key or not) whose own condition does not read `CI` or `GITHUB_ACTIONS` positively: the expression given to it, a conditional on the same line, or an enclosing `if` block. A CI read elsewhere does not count; a negated one (`not`, `!`, `not in`) publishes outside CI |

## Reading the table

- A blocking row is fixed before the review. The review lens in
  `writing-pact-tests` (`references/review-lens.md`) treats the table as
  settled and does not re-report it.
- A `parse` row is a gap, not a pass: say in the PR body which file was not
  checked, and why.
- `review` rows need a decision: fix, or say in the PR why the literal is
  meant to be exact (a fixed enum value, say). A UUID the consumer never
  reads wants a matcher or should leave the pact.
- `--json` carries the same rows with `severity`, `count`, `findings`
  (`path`, `line`, `rule`) and `truncated`; 20 findings per rule at most.

## What it does not check

- Whether the consumer test exercises the real client, whether the
  provider verification ran against a listening server, or whether state
  handlers are named right: read the tests, with `writing-pact-tests`.
- Matcher choice beyond presence (a regex too strict, a `like` on a field
  the consumer never reads).
- CI systems other than GitHub Actions, or what a broker holds. A deploy
  job named otherwise (`rollout` with no `environment:`), a deploy through
  a reusable workflow call, or a gate in a job not listed in `needs` is not
  recognised.
- Secrets in request query strings or under secret-named body keys
  (`password`, `api_key`) unless the value has a key prefix or JWT shape.
- A `publishVerificationResult` set from a variable: where the variable
  comes from is not followed.

## Sources

The pact file fields the rules read come from the V4 specification README
(https://github.com/pact-foundation/pact-specification/blob/version-4/README.md)
and the V4 schema (https://raw.githubusercontent.com/pactflow/pact-schemas/main/dist/pact-schema-v4.json);
the de-duplication and random-data rules from
https://docs.pact.io/getting_started/versioning_in_the_pact_broker.md; the
selector, versioning and can-i-deploy rules from
https://docs.pact.io/pact_nirvana.md and
https://docs.pact.io/pact_broker/advanced_topics/consumer_version_selectors.md;
fetched 2026-12-14. The pact file shapes (V4 `body.content` wrapper,
interaction-level `matchingRules` on messages, `providerStates[].name`) were
read from files written on 2026-12-14 with pact-python 4.2.0 /
@pact-foundation/pact 17.1.4. Calibrated on `../../tests/fixtures/planted-pacts/`
with its answer key.
