# claude-plugins

Claude Code plugins for sessions that run on an expensive model under a
tight token budget. The pattern in every plugin is the same: the expensive
model decides, cheap workers implement under a strict contract, and every
step that can be a script is a script.

| plugin | what it is | install name |
|---|---|---|
| **supervisor** | Guardrails in code for Fable-tier sessions: spawns are pinned to cheap workers (a bare one to its own `worker` agent), forks are denied, an expensive spawn needs a written brief, a priced per-session budget is enforced from the transcript, workers cannot stop without evidence, and a dead worker is named with what to do about it — retry once, or switch tier. Agents with pinned model and effort, skills for triage, delegation, decomposition and consultation, a ledger, a status line, and headless worker runs under a hard dollar cap. Small work stays inline: the policy names the threshold below which a worker's round trip costs more time than it saves. | `supervisor@konyklabs-plugins` |
| **py-testing** | Python test engineering: pytest project layout, Playwright API and browser tests, SQLAlchemy test fixtures, and the workflow for untangling a large unmerged test suite, with a deterministic inventory script and a Sonnet worker that has the stack skills preloaded. | `py-testing@konyklabs-plugins` |
| **prod-readiness** | Production-readiness and security scanning for API sample apps and developer portals: one deterministic scan emits a categorized report, external scanners are summarized to counts and never installed, an Opus auditor judges only the rows that need judgment. Twenty-five check classes from a real hardening pass, nineteen settled by the scanner. | `prod-readiness@konyklabs-plugins` |
| **terrain** | OpenTofu on AWS: a preflight that runs fmt, validate and whatever linters are on PATH (never installed, reduced to counts), structural checks for the Fargate, Lambda, IAM, secrets and state-locking traps no linter catches, a plan summary that fails closed on destroy or replace, a review lens with an Opus reviewer agent, and authoring references that carry patterns and traps and leave the argument catalogue to the live docs. | `terrain@konyklabs-plugins` |
| **github-actions** | GitHub Actions workflows: a preflight that runs actionlint and zizmor when on PATH (never installed, reduced to counts) and eleven structural rules for the pinning, permissions, `pull_request_target` and injection traps, a review lens with an Opus reviewer agent, and authoring references for reusable workflows, permissions and OIDC, supply chain and runtime shape. | `github-actions@konyklabs-plugins` |
| **ts-testing** | Vitest and TypeScript project skills, the py-testing shape for the TypeScript side: config shared with Vite, mocking and fake-timer rules, `test.extend` fixtures, typecheck mode, CI reporters and sharding; tsconfig for Node with `nodenext`, the TypeScript 6 and 7 default changes, strictness adoption, project references, type stripping; and a Sonnet test-implementer with both skills preloaded. | `ts-testing@konyklabs-plugins` |
| **vendorfake** | Skills for a consumer of vendorfake, the fake vendor APIs (Clover, Square, Toast, Lightspeed): adopting one into an e2e compose stack pinned to a release archive, testing against an installed fake, and extending the fake when it lacks a route, with a deterministic route fit check and evals that prove each skill triggers. | `vendorfake@konyklabs-plugins` |
| **pact** | Pact contract tests, Python first with a TypeScript frontend consumer: the current pact-python 4 and pact-js APIs and the traps a real run found (merge-on-write, state handlers bound by name, a verifier host mismatch, an unawaited `executeTest` that passes), a review lens, sharing pacts from no broker to PactFlow with no rewrite, and a preflight over pact files, workflows and test sources with ten rules. | `pact@konyklabs-plugins` |
| **signoff** | Reconciles an application's end-to-end coverage against what it does: explore, mine, tile, fill, report, human-readable test cases. Tiling coverage, recording test cases and the sign-off report are built and script-driven; explore and mine have no agent yet, so nothing yet writes `.qa/map.json` or `.qa/rules.json` on its own. | `signoff@konyklabs-plugins` |

Requirements: Claude Code 2.1.255 or later, `python3` 3.9 or later on PATH.
Nothing else: no pip, no npm, no network calls, no installs at run time
(`scripts/audit-deps.sh` proves it in CI).

## Install

Pick one of three, depending on what the machine can reach.

**A. From GitHub** (the repository is private; the machine needs git access
to it, over SSH or `gh auth` with `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1`):

```
claude plugin marketplace add konyklabs/claude-plugins
claude plugin install supervisor@konyklabs-plugins
claude plugin install py-testing@konyklabs-plugins
claude plugin install prod-readiness@konyklabs-plugins
claude plugin install terrain@konyklabs-plugins
claude plugin install github-actions@konyklabs-plugins
claude plugin install ts-testing@konyklabs-plugins
claude plugin install vendorfake@konyklabs-plugins
claude plugin install pact@konyklabs-plugins
```

Until the first pull request has merged, add the branch instead:
`claude plugin marketplace add konyklabs/claude-plugins@feat/60-claude-plugins`.

**B. From zips, no git access** (a work machine): build once anywhere that
has the checkout, copy the zips, load them directly.

```
bash scripts/dist.sh                       # dist/<plugin>.zip, from the committed tree, each scanned
claude --plugin-dir supervisor.zip --plugin-dir py-testing.zip --plugin-dir prod-readiness.zip --plugin-dir signoff.zip --plugin-dir terrain.zip --plugin-dir github-actions.zip --plugin-dir ts-testing.zip --plugin-dir vendorfake.zip --plugin-dir pact.zip
```

The zips are `git archive` output (nothing ignored can be inside) and each
one is checked by the readiness scanner's archive-hygiene rule before the
script reports it. They contain no tests.

**C. From a checkout, for development**: `claude --plugin-dir ./plugins/supervisor`.
An installed plugin is a versioned copy; edits in the checkout are not seen
until `version` in its `plugin.json` changes, so use `--plugin-dir` while
developing.

Verify: `claude plugin list` shows the nine as enabled; `claude plugin
details supervisor` shows 10 skills, 6 agents, 6 hooks and about 1,500
always-on tokens per session.

## Upgrading from 1.x (the plugin was called governor)

The plugin, its namespace, its script, its config file, its env vars and
its work directory are all `supervisor` now, and a session starts dormant.
Once, after updating the marketplace:

```
claude plugin uninstall governor@konyklabs-plugins && claude plugin install supervisor@konyklabs-plugins
mv ~/.claude/governor.json ~/.claude/supervisor.json          # or let the first `budget set` / `mode` write rename it
mv ~/.claude/plugins/data/governor-konyklabs-plugins ~/.claude/plugins/data/supervisor-konyklabs-plugins   # keeps the spend history
[ -d ~/.cache/governor ] && mv ~/.cache/governor ~/.cache/supervisor                                        # only for a checkout run: since 2.4.2 an installed copy reads its data dir, and what 1.x skill commands left here were per-session budgets, safe to delete
```

`GOVERNOR_STATE_DIR`, `GOVERNOR_CONFIG` and `GOVERNOR_DEBUG` became
`SUPERVISOR_*`; `.governor/` in a project became `.supervisor/`. Then arm a
session with `/supervisor:start <task>` or `/supervisor:on`.

## First session

Start `claude` in any project. The supervisor's SessionStart hook prints one
line: it is installed and dormant, and how to arm it. Until you do, a
dormant session pins nothing and denies nothing; it may receive a one-line
suggestion when a specialist agent matches a spawn, and a turn-limit warning
inside a worker. Then:

```
/supervisor:start <task>    the one entry point: arms the session, then interview, brief, triage, cut, budget profile, plan card
/supervisor:on [usd|profile] [reset]   arm without a brief; a number or profile is this session's own budget, reset counts spend from now
/supervisor:on              arm the session without a brief; /supervisor:off stands it down
/supervisor:budget          spend so far per model and subagent, and the budget
/supervisor:triage          sort the task in front of you into tiers
/supervisor:explore <q>     a question that is not yet a task: explore mode, then ship, spike or drop
/prod-readiness:readiness-review   scan a repository before a release
```

To track cost without interfering with anything (recommended for the first
day on a new machine), put this in `~/.claude/supervisor.json`:

```json
{"mode": "observe", "readout": "off"}
```

and add the status line printed by
`python3 <plugin root>/bin/supervisor.py statusline-snippet` to
`~/.claude/settings.json`. Nothing is denied or pinned in observe mode (a one-line
specialist suggestion or turn-limit warning can still appear);
the ledger still prices every turn. `docs/COST-TRACKING.md` is the runbook.
For the full run, from the brief to the budget gate, see `docs/PLAYBOOK.md`.

## For an agent picking this up

The human-facing sequence is `docs/PLAYBOOK.md`; this section is the reference.
Everything an agent needs to operate the plugins without reading the code.

**Skills** (slash commands, namespaced by plugin):

| skill | use it when |
|---|---|
| `/supervisor:start` | a task arrives as a sentence; one batched question round, brief, tier table, cut, budget profile, one plan card with go / adjust / explore |
| `/supervisor:on` | you want the guardrails now, without a brief; `/supervisor:off` stands the session down |
| `/supervisor:brief` | the interview alone: five questions at most, then `.supervisor/brief.md` |
| `/supervisor:explore` | a question is not yet a task; switches to explore mode, frames it in three lines, and ends in ship, spike or drop |
| `/supervisor:triage` | a non-trivial task starts; it writes the tier table before any work |
| `/supervisor:delegate` | implementation, test writing or a look-up is about to happen; spec first, worker second, evidence third |
| `/supervisor:decompose` | a change touches more than about five files or a branch is too big to review |
| `/supervisor:consult` | a session on a cheaper model needs one decision from Fable, with a brief |
| `/supervisor:budget` | spend, budget by number or profile, ceiling, modes, status line |
| `/supervisor:reflect` | the end of a session, or when something keeps being re-explained: the queued corrections, standing rules and preferences, one accept / edit / drop round, accepted ones written to auto memory with their reason |
| `/py-testing:testing-pytest-projects`, `testing-playwright-api`, `testing-playwright-browser`, `testing-sqlalchemy` | writing or fixing tests in that part of the stack |
| `/py-testing:untangling-test-suites` | a large or unmerged test suite nobody can review |
| `/prod-readiness:readiness-review` | before a release or a publish; runs the scan, judges the review rows, writes the report |
| `/prod-readiness:security-scanning`, `hardening-checks` | the detail, fix and false-positive note for one row of the scan |
| `/signoff:exploring-app` | validating `.qa/map.json` against the id and file formats before anything downstream trusts it |
| `/signoff:tiling-coverage` | building or refreshing `.qa/tiles.json` once the map and the mined rules exist, or on every later cycle |
| `/signoff:recording-test-cases` | writing a case to close a coverage gap, before a commit that touches `testcases/`, or exporting cases to Azure, Gherkin or Markdown |
| `/signoff:signoff-report` | writing `testcases/coverage.md` and the coverage section of a pull request |
| `/terrain:preflighting-tofu` | before pushing OpenTofu or Terraform on AWS, or judging whether a plan is safe: fmt, validate, the linters on PATH, the structural checks, the plan summary |
| `/terrain:reviewing-tofu` | reviewing a `.tf` diff: the nine classes in the order reviewers miss them, with the failure scenario each finding carries |
| `/terrain:authoring-aws-tofu` | writing or changing `.tf` for AWS: docs first (Context7 or the raw provider markdown), then the ECS Fargate, Lambda, IAM, networking and state references |
| `/github-actions:preflighting-workflows` | before pushing a workflow change or judging whether one is safe: actionlint and zizmor on PATH, the structural rules, exit 2 on a blocking row |
| `/github-actions:reviewing-workflows` | reviewing a `.github/workflows` diff: the ten classes in the order reviewers miss them, with the failure scenario each finding carries |
| `/github-actions:authoring-workflows` | writing or changing a workflow: docs first, then permissions and OIDC, SHA pins with version comments, reusable workflows, the two traps, caches and schedules |
| `/ts-testing:testing-vitest` | writing or fixing Vitest tests and `vitest.config.ts`: a mock never hit, a timer test that hangs, a slow or order-dependent suite |
| `/ts-testing:testing-typescript-projects` | tsconfig for Node, an import that resolves in the editor and fails at runtime, tests that type-check nothing, a TypeScript 6 or 7 upgrade |
| `/vendorfake:adopting-vendorfake` | wiring a vendor fake into compose or an e2e tier |
| `/vendorfake:testing-against-vendorfake` | a test against an installed fake, a 404, a missing webhook, a flaky shared unit |
| `/vendorfake:extending-vendorfake` | the fake lacks a route: fit check, file, build, consume before the tag |
| `/pact:writing-pact-tests` | a consumer Pact test or a provider verification in pytest or Vitest, a pact file with stale interactions, a verifier that hangs or fails with no detail, reviewing Pact tests |
| `/pact:sharing-pacts` | pact files into CI with no broker, the open-source broker or PactFlow, selectors, pending and WIP, can-i-deploy, record-deployment |
| `/pact:preflighting-pacts` | before pushing pact tests or a pact workflow: the ten rules, exit 2 on a blocking row |

**Agents** (spawn by `subagent_type` with no `model`, since the definition pins it; `supervisor.py agents` lists every installed one with its route, the file shapes a specialist is for):

| agent | model, effort | job | report contract |
|---|---|---|---|
| `supervisor:scout` | haiku, medium | look-ups; returns `path:line`, never whole files | `## Findings` with path:line |
| `supervisor:implementer` | sonnet, medium | implement a written spec, run its tests | worker |
| `supervisor:senior-implementer` | opus, high | the same, for hard slices | worker |
| `supervisor:reviewer` | opus, medium | three modes: a diff against its spec (default), falsify a design note's claims, false-failure on a set of tests | JSON findings with failure scenarios |
| `supervisor:architect` | fable, high | one structured decision; spawn only with a brief | decision record |
| `supervisor:worker` | sonnet, medium | catches a bare `general-purpose` spawn; every tool, no spec | none |
| `py-testing:test-implementer` | sonnet, medium | test slices, four stack skills preloaded | worker |
| `prod-readiness:scanner` | sonnet, medium | run the scan and the installed tools | worker |
| `prod-readiness:auditor` | opus, medium | judge the scan's review rows | JSON findings with failure scenarios |
| `terrain:tofu-reviewer` | opus, medium | the infrastructure lens on a `.tf` change, `reviewing-tofu` preloaded, read-only | JSON findings with failure scenarios, plus the checklist items walked |
| `github-actions:workflow-reviewer` | opus, medium | the CI lens on a workflow change, `reviewing-workflows` preloaded, read-only | JSON findings with failure scenarios |
| `ts-testing:test-implementer` | sonnet, medium | Vitest and TypeScript slices, both skills preloaded | worker |

The **worker contract**, enforced by a hook at `SubagentStop`: `## Result`
with DONE, PARTIAL or BLOCKED; `## Changed files`; `## Evidence` with each
command on a `$ ` line and its output, and every such command must appear
as a real Bash call in the worker's transcript. A report missing any of it
is sent back (twice at most).

**Scripts** (the deterministic steps; the model invokes, never re-derives):

| command | does |
|---|---|
| `supervisor.py status` / `budget show|set|ceiling|history` | the ledger, the budget by number or profile, the ceiling |
| `supervisor.py check-report FILE --contract worker` | the contract check as a command |
| `supervisor.py agents [--json]` | every installed agent: model, effort, maxTurns, route, first sentence of its description; routed specialists first |
| `supervisor.py brief check FILE` / `brief template` | the task-brief lint (headings, one-line task, checkable done items, evidence command, procedure) and the format it fills; the brief skill runs both |
| `supervisor.py mode [show\|explore\|enforce\|observe] [--user\|--project]` | the mode, per project in the user's file; a project file may only set enforce |
| `supervisor.py plan build slices.json` / `plan check plan.json` | slices to levels; refuses cycles and same-level file conflicts |
| `supervisor.py run-worker --spec FILE --agent supervisor:implementer --budget 2` | one slice, headless, under `--max-budget-usd`, report checked; prints one `VERDICT:` line |
| `supervisor.py run-level PLAN.json --level N [--parallel K] [--retries N]` / `runs [PLAN]` | every slice of a level as a supervised headless worker: worktree each under `.supervisor/wt/<plan>/<id>`, retry on overload, resumable index, `--setup` once per new worktree, one `VERDICT:` line per slice |
| `supervisor.py spec check FILE` | a slice spec before dispatch: refuses one over the size cap, warns on mixed kinds of work, too many items or files, or a lookup the conductor owed |
| `supervisor.py statusline-snippet` | the settings fragment for the status line |
| `inventory.py tests [--json] [--diff before.json]` | test-suite facts; the diff is the integration evidence |
| `readiness.py [ROOT] --tier precommit|release [--only id,id] [--json]` | the categorized scan; full report in `.readiness/report.json` |
| `preflight.py DIR [--json]` | fmt, validate, tflint, trivy, checkov if on PATH; one row per tool, `skip` is never a pass; findings as `path:line rule` |
| `hcl_checks.py DIR [--json]` | the structural traps no linter catches (Fargate shape, unmanaged log group, Lambda hash, secrets, locking, star IAM, hardcoded ids), modules included; exit 2 on findings |
| `plan_summary.py tfplan.json [--allow ADDR ...] [--json]` | `tofu show -json` to a table; exit 2 on any destroy, replace or forget not allow-listed; never prints attribute values |
| `scripts/dist.sh`, `scripts/validate.sh`, `scripts/audit-deps.sh` | zips, strict validation, dependency audit |

`supervisor.py` lives at `plugins/supervisor/bin/`, `inventory.py` under
`plugins/py-testing/skills/untangling-test-suites/scripts/`, `readiness.py`
under `plugins/prod-readiness/skills/readiness-review/scripts/`, the three
terrain scripts under `plugins/terrain/skills/preflighting-tofu/scripts/`.
Inside a skill, `${CLAUDE_PLUGIN_ROOT}` and `${CLAUDE_SKILL_DIR}` resolve them.

**Configuration**: `~/.claude/supervisor.json` for the user (per-project
entries under `"projects": {"/abs/path": {...}}`), `.claude/supervisor.json`
in a project, which may only tighten. Keys and defaults, each with the
reason for its value, are `DEFAULTS` in `supervisor.py`. The scanner reads an
optional `.readiness.json` at the scanned root; its own `disable` list is
honoured only when passed with `--config`.

**State**: `~/.claude/plugins/data/<plugin>-<marketplace>/`. Hooks and skill
commands pass it as `--state-dir "${CLAUDE_PLUGIN_DATA}"`; a bare CLI call
derives it from the install path, or uses `<plugin>-inline` from a checkout
when a `--plugin-dir` session has made it, else `~/.cache/supervisor`.
`SUPERVISOR_STATE_DIR` overrides all of these:
per-session ledgers, `history.jsonl`, `errors.log`; the scanner writes
`.readiness/` into the scanned repository. Add `.supervisor/` and
`.readiness/` to `.gitignore` in projects that use them.

## supervisor in one minute

- Installed is not armed. A session starts dormant: spend is tracked and
  the model cannot invoke the plugin's skills on its own; a dormant session
  pins nothing and denies nothing; it may receive a one-line suggestion when
  a specialist agent matches a spawn, and a turn-limit warning inside a
  worker. You arm it: `/supervisor:start <task>` (the
  full flow), `/supervisor:on` (guardrails without a brief) or
  `/supervisor:explore <question>`; `/supervisor:off` stands it down. A project
  that wants it always on sets `mode: enforce` in its config.
- A task starts with `/supervisor:start`: one batched round of at most four
  questions, then `.supervisor/brief.md` in one fixed format, linted by a
  script, the tier table, the cut when the work is large, a budget profile,
  and one plan card: go, adjust, or explore instead.
- A spawn that names no model is pinned to `sonnet` (configurable) instead
  of inheriting Fable; the session's own permission rules still apply. A
  `fork` is denied. A spawn *onto* Fable is allowed only with a brief
  carrying `## Question`, `## Context`, `## Definition of done`, and at most
  three per session.
- When expensive-tier spend reaches the budget (default 15 USD at API list
  price, subagents included), tool calls are denied with a reason; spawning
  a cheap worker stays allowed. `/supervisor:on medium` or `/supervisor:on 50`,
  typed, gives this session its own budget (two sessions in one directory
  hold different ones; no file is edited) and `/supervisor:on reset` counts
  spend from now; `/model opus` keeps the context and lifts the gate;
  `/supervisor:budget set 25` raises the project default. All capped by
  `budget ceiling`. A budget of 0 is a closed gate, never an open one.
- Four modes. `off` (default): dormant until armed for the session.
  `enforce`: as above. `observe`: prices everything and refuses nothing.
  `explore`, for a question that is not yet a task: workers still pinned
  and forks denied, report contracts off, and the budget a one-time
  checkpoint (ship, spike or drop) instead of a wall; `/supervisor:explore`
  arms it, `/supervisor:start` switches back.
- Two ways to run it. **Fable conducts**: the session is Fable and the hooks
  keep it from doing the cheap work. **Fable consults**: the session is Opus
  or Sonnet and `supervisor:architect` is Fable, called with a brief for the
  one decision that needs it; cheaper by construction.

Prices are in `plugins/supervisor/bin/pricing.json` with the date checked; a
model missing from the table is charged at the top rate and flagged.

## py-testing in one minute

Five sourced skills (each ends with its sources and fetch date, and says
where the docs were silent), `scripts/inventory.py` for the facts a
decomposition needs (shadowed fixtures, duplicated tests, unregistered
markers, shared fixtures, a first cut of slices with one command each), and
`py-testing:test-implementer`, a Sonnet worker with the four stack skills
preloaded.

## prod-readiness in one minute

```
readiness.py --tier precommit   # archive hygiene, custom credential and identifier shapes, HTML sinks
readiness.py --tier release     # all 19 checks plus whichever of gitleaks, pip-audit, bandit, semgrep, osv-scanner, trivy, npm audit, lychee is on PATH
```

Stdout is a bounded table (`pass` / `fail` / `review` / `skip` per check);
findings are `path:line` and a rule name, never the matched text, and every
string that comes from the scanned repository is sanitized and marked
(`cfg:`, `<tool>:`). The workflow: `prod-readiness:scanner` runs it,
`prod-readiness:auditor` judges the `review` rows, the conductor reads two
tables. Checks that need running code (a create-then-poll flow that fails
silently, a vendor key mode) are written as tests in the references and
delegated as slices. External tools are documented with install-from-
maintainer, pin-and-checksum guidance and are never installed by the plugin.

## github-actions in one minute

```
preflight.py .                                 # actionlint and zizmor when on PATH, reduced to counts; the structural rules always
preflight.py . --allow-unpinned ORG/.github/   # your org's reusable workflows ride @main by policy
```

Stdout is a bounded table (`pass` / `fail` / `skip` per check); findings are
`path:line rule`, never workflow text. Blocking rows (an unpinned action, a
fork head checked out under `pull_request_target`, event text inside `run:`,
`write-all`, secrets inherited across organisations) exit 2. The workflow:
run the preflight, paste the table, ask `github-actions:workflow-reviewer`
for what no tool sees (trust boundaries, token scope, secrets flow, caches
across trust levels, a deploy that cancels itself). `authoring-workflows`
carries the shape that passes, with OIDC instead of keys and SHA pins with
version comments.
## ts-testing in one minute

Two skills and one agent. `testing-vitest`: one `vitest.config.ts` that
shares `vite.config.ts`, `projects` not `workspace`, `vi.mock` hoisting and
`vi.hoisted`, fake timers on in `beforeEach` and off in `afterEach`,
`test.extend` fixtures with scopes, `*.test-d.ts` through `--typecheck`,
`vitest run --shard` with `--merge-reports` in CI, and the flakiness order
(timers left on, unawaited `resolves`, `isolate: false` with module state).
`testing-typescript-projects`: `nodenext` with `.js` extensions, an editor
config and a build config, `erasableSyntaxOnly` so Node can strip the
types, `paths` only with a runtime resolver, `types: []` since TypeScript
6, `tsc --noEmit` as the gate a Vitest run does not provide.
`ts-testing:test-implementer` is Sonnet with both preloaded and the
evidence contract: `vitest run` and `tsc --noEmit` output pasted.

## vendorfake in one minute

Three skills, no agent. `adopting-vendorfake`: the fit check first, an image
installed from the release archive behind one `VENDORFAKE_REF` ARG, a
compose service on `no-faults` with its health check and a loopback port,
the seeded settings, the first journey and its two red runs, `GET
/__unit/requests` as the oracle. `testing-against-vendorfake`: the four
bindings, the driver, webhooks, chaos and provenance, seeds, and what a 404
means. `extending-vendorfake`: `scripts/fit_check.py` over `vendorfake
routes --json` (fit, method mismatch, missing; exit 1 on any gap, 2 on an
empty or malformed inventory), then
file, build in the fake's conventions, and consume the branch before its
tag. Three evals, one per skill; `adopt-clover-compose` scaffolds a small
generic consumer first, so it runs with `--scaffold`.

## pact in one minute

Three skills, no agent. `writing-pact-tests`: when a contract test is the
right test, docs first (the docs.pact.io Python page describes the removed
client), the consumer and provider workflows, and the trap table from a
real run with pact-python 4.2.0 and pact-js 17.1.4: one `Pact` per test,
write only on success, delete the pact directory once on the xdist
controller, a listening server in a thread, `Verifier` host matching the
transport, state handlers bound by name, `verify()` detail in `output()`,
`await executeTest`. References for Python, TypeScript and the review lens.
`sharing-pacts`: no broker, the open-source broker, PactFlow, and the
no-rewrite rule (`PACT_BROKER_*` only, SHA and branch, results from CI).
`preflighting-pacts`: `scripts/preflight.py` over pact files, workflows and
test sources; findings are `path:line rule`, never a value; exit 2 on a
duplicate description, a missing spec version or a secret-shaped value.
Three scaffolded evals, one per skill, not yet run.

## Development

```
bash scripts/validate.sh                              # strict manifest, skill and agent validation
python3 scripts/digests.py                            # every skill digest fresh (60 days), table per file; --json; --changed-from REF; its own CI job
bash scripts/audit-deps.sh                            # stdlib-only imports, no network code, what CI pulls
uv run --with pytest python -m pytest -q plugins scripts   # hook engine, inventory, scanner and digest-check tests
uv run --python 3.9 --with pytest python -m pytest -q plugins scripts   # the floor the scripts promise
bash scripts/dist.sh                                  # zips for machines with no git access
claude --plugin-dir ./plugins/supervisor                # try a plugin without installing
SUPERVISOR_DEBUG=1 claude ...                           # record hook input shapes (redacted) to the state dir
```

CI runs the first five (validate, digests, audit, the tests on 3.13 and on
the 3.9 floor) plus the org's review gate, proprietary scan and title lint;
the last three are local. The digest check is the digest rule from the workspace's skills
strategy made enforceable: a skill that depends on external documentation
keeps a dated digest (`fetched YYYY-MM-DD` next to its sources in
`references/*.md`, and in `SKILL.md` when it cites docs itself), and a digest
older than 60 days is a red check on a pull request that edits that file and on every release (a missing or malformed marker is red on every pull request). Refreshing one means re-reading the cited
pages (Context7 when its MCP server is present, the raw source otherwise),
applying what changed, and only then writing today's date; a bumped date
with no re-read is what a lens round is for. A references file that is the
repository's own material, such as a template, carries the comment
`<!-- no external sources: why -->` instead of a date. `evals/` under each plugin holds `claude plugin eval` cases in
the early-access layout; run them with `claude plugin eval plugins/<name>
--runs 1 --model sonnet --judge-model haiku --max-cost-usd 5 --no-publish`
once the feature is enabled for the account.

`CLAUDE.md` at the root carries the rules for working in this repository.
`docs/ARCHITECTURE.md` is the design and its verification record;
`docs/COST-TRACKING.md` is the cost runbook and the supply-chain statement.

## Repository map

```
.claude-plugin/marketplace.json        the marketplace (konyklabs-plugins)
plugins/supervisor/                      bin/supervisor.py, hooks/hooks.json, agents/, skills/, tests/, evals/
plugins/py-testing/                    skills/ (5, with references and scripts/inventory.py), agents/, tests/, evals/
plugins/prod-readiness/                skills/ (3, with references and scripts/readiness.py), agents/, tests/, evals/
plugins/signoff/                       formats.md, skills/ (4: exploring-app, tiling-coverage, recording-test-cases, signoff-report), tests/, evals/; no agents yet
plugins/github-actions/               skills/ (3: authoring-workflows with references, preflighting-workflows with scripts/preflight.py, reviewing-workflows), agents/, tests/ (planted-workflows fixture), evals/
plugins/ts-testing/                   skills/ (2: testing-vitest, testing-typescript-projects, with references), agents/, evals/; no scripts
plugins/vendorfake/                    skills/ (3: adopting-vendorfake, testing-against-vendorfake, extending-vendorfake with scripts/fit_check.py), tests/, evals/; no agents
plugins/pact/                          skills/ (3: writing-pact-tests with references, sharing-pacts, preflighting-pacts with scripts/preflight.py), tests/ (planted-pacts and clean-pacts fixtures), evals/; no agents
scripts/                               validate.sh, audit-deps.sh, dist.sh
docs/                                  ARCHITECTURE.md, COST-TRACKING.md, PLAYBOOK.md
.github/workflows/                     validate (manifests, audit, hooks on 3.9 and 3.13) plus the org callers
```

## Status

0.1.0, the first set. Driving tasks: konyklabs/roadmap#60 (supervisor,
py-testing) and #61 (prod-readiness, deterministic helpers). `signoff` build
A — the tile, cases and report scripts and skills, no agents — is in,
driven by konyklabs/roadmap#120; build B (the explore and mine agents) and
build C (filling the gaps through workers, with a TypeScript Playwright
skill) follow, #121 and #122.
