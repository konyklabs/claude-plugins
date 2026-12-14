# claude-plugins

Claude Code plugin marketplace (`konyklabs-plugins`): `supervisor` (token
guardrails for expensive-model sessions), `py-testing` (Python test
engineering skills), `prod-readiness` (security and readiness scanning),
`signoff` (end-to-end coverage reconciliation), `terrain` (OpenTofu on AWS),
`github-actions` (workflows: preflight, review lens, authoring),
`ts-testing` (Vitest and TypeScript project skills), `vendorfake` (the
consumer side of the fake vendor APIs), `pact` (consumer-driven contract
tests: writing, sharing, preflight).
`README.md` says how to install and use them; this file is for working on
them.

## Before any commit

```
bash scripts/validate.sh                                        # must end: all manifests and components valid
python3 scripts/digests.py                                      # must end: digests: N fresh … with no stale, missing or malformed
bash scripts/audit-deps.sh                                      # must end: audit ok
uv run --with pytest python -m pytest -q plugins scripts        # all green, paste the summary line
uv run --python 3.9 --with pytest python -m pytest -q plugins scripts   # 3.9 is the floor the scripts promise
```

Paste the output in the commit or PR; never say "tests pass" without it.

## Rules that shape every change

- **Standard library only, no network.** The plugins' Python scripts import
  nothing outside the stdlib and open no sockets; the audit fails
  otherwise. External tools are run only if already on PATH, never
  installed, and their output is reduced to counts.
- **Findings never carry matched text.** A finding is `path:line` plus a
  rule name. Every string that originates in a scanned repository or a tool
  is sanitized, length-capped and origin-marked before it reaches a report.
  The report is untrusted input to the model that reads it.
- **Fail closed.** A tool that errors, times out or is missing is a
  `review` or `skip` row with its reason, never a `pass`. An unknown model
  is priced at the top rate. A budget of 0 is a closed gate.
- **Project config may only tighten.** `.claude/supervisor.json` in a
  repository can lower a budget or forbid forks; it cannot loosen anything.
  Loosening lives in the user's own file.
- **Deterministic first.** A step that can be a script is a script with a
  test; a skill tells the model to run it, not to reason it out. Every
  constant carries the reason for its value.
- **Skills**: third-person descriptions with the words a person would type;
  SKILL.md under 150 lines; references one level deep with a contents list;
  one home per fact; sources and fetch dates at the end (`fetched YYYY-MM-DD`,
  checked by `scripts/digests.py`: older than 14 days is a red check; a
  references file of the repository's own making carries `<!-- no external sources: why -->`);
  where the docs are silent, say so. Live argument-level docs come from Context7 (or the raw
  source the skill names); a reference carries patterns and traps, never
  a catalogue that rots.
- **Agents**: pin `model` and `effort` in frontmatter (subagents otherwise
  inherit the session's effort); state the report contract; keep tools to
  what the job needs.
- **Cleanroom.** No company, product, vertical, hostname or account
  identifier anywhere, including examples and fixtures. Technology names
  are fine. Placeholders are obvious placeholders. A vendor named to
  describe a publicly documented API, and the open-source tool a plugin
  exists for (vendorfake, its GitHub URL), are technology names —
  vendorfake's own `AGENTS.md` makes the same carve-out; a consumer of such
  a tool is still described only generically.

## Conventions

- Branches `<type>/<roadmap-issue>-<slug>`; PR titles are conventional
  commits carrying the task ref (`konyklabs/roadmap#N`); squash merges.
- Every change is reviewed locally with the org's lens prompts
  (`konyklabs/.github` `review/lenses/`) before the single push; findings
  are fixed with a test each or answered on the driving issue.
- An installed plugin is a versioned copy: bump `version` in the plugin's
  `plugin.json` (and the release-please manifest keeps it in step) or
  develop with `claude --plugin-dir ./plugins/<name>`.
- `SUPERVISOR_DEBUG=1` writes redacted hook-input shapes to the state dir;
  use it to verify a hook contract against a real session.
- Zips for machines without git access come from `scripts/dist.sh` only
  (committed tree, tests excluded, archive-hygiene checked).

## Where things are

- Design and verification record: `docs/ARCHITECTURE.md`.
- Cost runbook and supply-chain statement: `docs/COST-TRACKING.md`.
- Operator playbook: `docs/PLAYBOOK.md`.
- Hook engine: `plugins/supervisor/bin/supervisor.py` (one file); prices in
  `pricing.json` beside it, with the date checked.
- Scanner: `plugins/prod-readiness/skills/readiness-review/scripts/readiness.py`.
- Inventory: `plugins/py-testing/skills/untangling-test-suites/scripts/inventory.py`.
- signoff scripts: `plugins/signoff/skills/*/scripts/` (formats in
  `plugins/signoff/formats.md`).
- terrain scripts: `plugins/terrain/skills/preflighting-tofu/scripts/`
  (`preflight.py`, `hcl_checks.py`, `plan_summary.py`); planted-defect
  fixture and answer key in `plugins/terrain/tests/fixtures/planted-stack/`.
- github-actions scripts: `plugins/github-actions/skills/preflighting-workflows/scripts/preflight.py`;
  planted-defect fixture and answer key in `plugins/github-actions/tests/fixtures/planted-workflows/`.
- vendorfake script: plugins/vendorfake/skills/extending-vendorfake/scripts/fit_check.py;
  evals scaffold a generic consumer in plugins/vendorfake/evals/adopt-clover-compose/fixture.sh.
- pact script: `plugins/pact/skills/preflighting-pacts/scripts/preflight.py`;
  planted-defect fixture and answer key in `plugins/pact/tests/fixtures/planted-pacts/`.
- Driving tasks: konyklabs/roadmap#60, #61, #120, #130, #157, #158, #180 and #193.
