# Architecture

What this repository is, why it is shaped this way, what is enforced in code
versus advised in prose, and what was verified against what. Driving task:
konyklabs/roadmap#60. Spec facts below were fetched from code.claude.com on
2026-09-02 against Claude Code 2.1.258; anything observed rather than
documented says so.

## The problem

A Claude Code session on Fable pays 10 USD per million input tokens and 50
per million output, twice Opus and five times Sonnet. The expensive tokens
are rarely the hard decisions. They are:

1. **Tool output read by the conductor.** Every `Read`, every `Bash` result,
   every subagent report flows through the session's context at the
   expensive rate, and a long implementation loop is mostly that.
2. **Spawns that inherit.** A subagent with no model pinned runs on the
   session's model. A subagent with no effort pinned runs at the session's
   effort. Observed: a Sonnet worker spawned from a Haiku session ran at
   `xhigh`, the user's saved default. A `fork` copies the entire context onto
   the parent model.
3. **Workers that report prose.** A worker that says "tests pass" costs the
   conductor a re-run to find out, at the expensive rate.

The upstream request for a `PreAgentSpawn` hook that would route spawns by
cost (anthropics/claude-code#55144) is closed as not planned, and no plugin
found in the official or community marketplaces enforces a model choice or a
budget; the closest are observability hooks. So the guardrails are built
here, from the hook events that do exist.

## Two plugins, not one

`supervisor` is generic: it knows about models, spend and contracts, nothing
about Python. `py-testing` is a domain: it knows about pytest, Playwright and
SQLAlchemy, and reuses the supervisor's report contract for its worker. The
next domain (TypeScript, a framework, a vendor API) becomes a third plugin
beside `py-testing` without touching the supervisor. Each installs on its own.

## supervisor: what is enforced, and how

Everything below is a hook in `hooks/hooks.json` calling one stdlib Python
file, `bin/supervisor.py`, with the hook's JSON on stdin. Python because the
decisions need JSON, regexes and a small state file, and because a bash
implementation of the same logic would not be testable. Stdlib only so the
plugin has no install step.

| guardrail | event | mechanism | verified |
|---|---|---|---|
| A model-less spawn is pinned to the worker model | `PreToolUse` on `Agent` | `hookSpecificOutput.updatedInput` rewrites `model`, with no permission decision so the session's own rules still apply | real session: `general-purpose` spawn rewritten, subagent transcript shows `claude-sonnet-5`, with and without a `permissionDecision` |
| `fork` is denied | `PreToolUse` on `Agent` | `permissionDecision: deny` | real session: denied with reason |
| A spawn onto the expensive tier needs a brief | `PreToolUse` on `Agent` | deny unless the prompt has `## Question`, `## Context`, `## Definition of done`, is under 8000 chars, and the session has consults left (3) | unit tests |
| Budget gate | `PreToolUse` on every tool | ledger from the transcript; deny when expensive-tier spend ≥ budget and the caller's own model is expensive; a spawn onto a cheap worker stays allowed; a budget of 0 is a closed gate | unit tests; ledger priced a real session |
| Worker report contract | `SubagentStop` | `decision: block` with the missing sections, at most twice per agent; every `$` command in the evidence must appear as a Bash call in the worker's transcript | unit tests; real session: a compliant report passed without a block |
| Policy and spend in context | `SessionStart`, `UserPromptSubmit` | `additionalContext` | real session: state written, readout generated |
| Session history | `SessionEnd` | append to `history.jsonl` | unit tests |

Agent definitions carry `model:` and `effort:`; both fields are documented
and effort was verified in a real session (`supervisor:implementer` ran on
`claude-sonnet-5` at `medium` while the session default was `xhigh`).

### Configuration is tighten-only from a project

Three files: the user's `~/.claude/supervisor.json` (with per-project entries
under `projects`), the project's `.claude/supervisor.json`, and
`$SUPERVISOR_CONFIG`. A project file may only tighten the guardrail keys
(lower the budget, forbid forks, add expensive models, keep enforcement
on); a loosening is ignored and reported in the readout and in
`budget show`. The reason is the obvious attack: a cloned repository ships
a config that turns the supervisor off for whoever opens it. Every value is
type-checked, and a bad value falls back to the previous one rather than
crashing the hook into silence. `mode: observe` and `readout: off` exist for
tracking without interference and are user-level decisions for the same
reason.

### Concurrency

Every tool call from every worker is its own hook process, and they run at
the same time. The ledger takes an exclusive `flock` on a per-session lock
file from load to save (bounded wait, then skip the write rather than stall
the session), and writes through a temp file named by pid, so counters such
as the consult cap are not lost and the state file cannot be torn.

### The ledger

Claude Code writes one JSONL line per content block, repeating the message's
`usage` on each line, so the ledger deduplicates on `message.id`. Subagent
transcripts live in `<session>/subagents/agent-<id>.jsonl` and are read the
same way, attributed to the agent id. Cache writes are split into the two
TTL tiers the transcript reports (`cache_creation.ephemeral_5m_input_tokens`
and `_1h_`), because they are priced differently. Parsing is incremental: a
byte offset per file, whole lines only, so the `PreToolUse` hook, which runs
before every tool call, parses only what was appended since the last call.

The transcript schema is not documented. It was observed on 2.1.258 and the
tests synthesise exactly that shape. If a future version changes it, the
ledger degrades to zero spend and the gate stays open; the hook never fails
closed, because a broken guardrail must not lock the user out of their own
session. Errors go to `errors.log` in the state dir.

State lives in `${CLAUDE_PLUGIN_DATA}` (survives plugin updates; documented),
passed as `--state-dir` from `hooks.json` and from every state-touching command
in a skill body — Claude Code substitutes the placeholder in both, but never
exports it to a Bash tool shell (manifest reference, fetched 2026-09-29), so a
skill command without the flag read an empty `~/.cache/supervisor` and
`learnings show` reported nothing pending. A bare CLI call now derives the
data dir from the install path (`plugins/cache/<marketplace>/<plugin>/<ver>/`
→ `plugins/data/<plugin>-<marketplace>/`), then `<plugin>-inline` when it
exists, then `~/.cache/supervisor`. Verified: a `--plugin-dir` session wrote to
`~/.claude/plugins/data/supervisor-inline/`.

### Prices

`bin/pricing.json`, USD per million tokens at Anthropic first-party list
rates, with the date checked. On a subscription the dollars are notional;
the ratios between models are what the budget expresses. The gate counts
only expensive-tier spend, so a Fable session that delegates well can run
long: the workers' Sonnet spend does not consume the budget.

### What is advised, not enforced

The hooks cannot make the conductor delegate. They make the cheap path
cheaper than the expensive path (a worker spawn costs one line; a fork is
refused; a brief-less consult is refused) and they make the spend visible
every turn. The skills carry the rest: `triage` says which tier a task
deserves, `delegate` says how a spec is written and evidence read,
`decompose` says how a large change becomes levels of slices. A plugin
cannot ship standing rules (no `rules/`, no CLAUDE.md; documented), so the
policy arrives through the SessionStart hook as context, and it is short.

### The inline threshold (2026-09-27)

The first policy said "everything else goes to a worker" and "do not read
files yourself", with no size below which that stops being true. A census
of the 493 subagents this machine ran between 2026-08-25 and 2026-09-27
(konyklabs/roadmap#148) measured what that costs in time rather than
dollars: a median 9 min per subagent, 1.5 min per scout look-up, and in
sessions that delegated, 40-100% of the session's active minutes with at
least one worker outstanding. The dollars were fine; the waiting was not,
and the operator's verdict was that the main session "does very little" and
the work "slows down like crazy".

So the policy, the triage rubric, `start`, `brief` and `delegate` now name
a threshold: under about three files, nothing that runs in parallel, no
output that would flood the context, the conductor does the work itself and
records it in one line. Delegation is for work that is parallel, wide, or
long enough to earn a round trip. The hooks are unchanged: they still pin,
deny and price; what changed is the advice, because the advice was the
cause. `test_policy_states_the_inline_threshold` keeps the wording from
regressing to the old rule.

### Learnings: capture by hook, write by review (2026-09-27)

The operator's ask (roadmap#148, #150) was a setup that stops needing the
same thing re-explained. The research settled the shape before the code:
every product that auto-writes instructions from sessions either grew an
approval step (Beacon, claude-reflect, Letta's review option) or removed the
feature (Cursor 2.1); rules files that lose the reason for an instruction
triple in size and cannot be pruned (arXiv 2608.11095); `SessionEnd` has a
1.5 s budget, too short for a model pass, and a hook that ran a model per
prompt would cost a call each time and could invent a lesson.

So the capture is deterministic and the writing is a person's decision.
`capture_learning`, called from the UserPromptSubmit handler in every mode,
matches the prompt against `LEARNING_PATTERNS` (a correction's opening, a
standing-rule phrase, a preference phrase), skips slash commands, expanded
skill markup and anything under 20 characters, and appends one row — the
prompt, the assistant text it answers, the kind, a digest that stops a
repeat — to `learnings/<project key>.jsonl` under the state directory, keyed
by the project root (`project_root`: the nearest `.git`), never inside the
repository: the deep lens on the first cut showed a queue file in the tree is
one `git add .` from committing a prompt that carried a secret or an employer
term, and `.supervisor/` is excluded only where a worktree was made. It never returns
anything to the session and never raises past `log_error`. The `learnings`
verb shows, acks and clears the queue; `/supervisor:reflect` is the review:
one question round, accept / edit / drop per row, accepted rows written to
auto memory in its own format with a **Why** line, a contradiction written
as an edit to the memory it supersedes, and the rows acked. CLAUDE.md and
rules files are never written by the skill; a lesson that belongs there is a
proposal in its report.

Verified: unit tests on the kinds, the dedupe, the off switch, the CLI and
the never-raise path. Not yet verified: a week of real use, which is the
spike's definition of done.

### Opus 5.5 (2026-09-27)

A `supervisor:reviewer` pinned to `opus` ran on `claude-opus-5-5` in a
session transcript on 2026-09-27: Claude Code's alias had moved. The alias
in `pricing.json` follows it, Opus 5.5 has its own row ($4/$20, cache read
$0.20; by longest-prefix it would have priced as Opus 5 at $5/$25), and a
quota hit is now compared by family (`Pricing.family`), so a limit hit
recorded under either Opus id denies spawns onto both. Opus 5.5 at medium
effort costs 2x Sonnet 5, not the 2.5x the worker-model comment assumed
when it was written; `worker_model` is still Sonnet, and the comment says
why.

### Price table refresh (2026-12-14)

`pricing.json` had not been checked since 2026-09-27, and a new minor
version was priced silently by its parent's row: Fable 5.2 landed on Fable 5
by longest prefix and paid its $1.00 cache read, five times the real $0.20.
Every row was checked against the live pricing page
(https://platform.claude.com/docs/en/about-claude/pricing, fetched
2026-12-14). Fable 5.2 and Mythos 5.2 ($8/$40, cache read $0.20), Sonnet 5.5
($2/$10, cache read $0.10) and Haiku 5.5 got rows; the existing rows were
correct. The `fable`, `sonnet` and `haiku` aliases moved to the new rows;
`opus` stays on Opus 5.5. Opus 5.5 against Sonnet 5.5 is still 2x.

Haiku 5.5 has two tiers chosen per request by prompt length (input, cache
reads and both cache-write tiers): at most 100,000 tokens pays $0.10/$0.50,
more pays $0.50/$2.50. `Pricing.cost_usd` already prices one usage record at
a time, so the tier is chosen per request (`Pricing.rates`). The row's top
level is the dearer tier and the short-prompt rates are nested, so any path
that misses the tier logic over-prices rather than under-prices.

A model id that reaches a row only by a version suffix (`claude-fable-5-3`
on `claude-fable-5`) is still priced by that row, and is now named in the
per-turn readout, the `status` report and the status line with the row it
was priced as (`Pricing.inherited`). A release date on a row
(`claude-opus-5-5-20260927`) is that row and is not flagged; an id with no
row at all is still charged at the top rate and listed as unpriced.

### The brief: interview, then lint

The flow above is only as good as the brief it starts from, and a
one-sentence prompt is not a brief. `/supervisor:brief` closes the gap in one
turn: at most five structured questions (`AskUserQuestion`, one round at a
time, the recommended option first), then `.supervisor/brief.md` in the one
format the rest of the flow reads (`skills/brief/references/brief-template.md`:
task, definition of done, evidence command, out of scope, decisions already
made, assumptions, procedure), then `supervisor.py brief check` on the file.

Design choices, each with its reason:

- **A skill, not a hook.** `updatedInput` exists only for tool events; a
  `UserPromptSubmit` hook can add context but cannot rewrite the prompt into
  a brief, and it cannot ask a question.
- **In the main session, not a fork.** `AskUserQuestion` is not available
  inside subagents; the interview has to run where the user is.
- **`model: sonnet` for the turn.** The rubric is fixed and the user supplies
  the judgment, so the interview is execution, not decision. The override
  lasts for the invoking turn; the triage on the next prompt runs on the
  session model.
- **Five questions, one round at a time.** spec-kit's `clarify` caps at
  five; the Ambig-SWE finding is that engagement drops after about three
  clarification turns. Gaps that were not asked about are written as
  assumptions, one line each: a brief that hides its guesses is the failure
  mode, and the user strikes a line faster than they answer a question.
- **The lint is a script with a reason per rule.** Required headings; a
  one-line task under 240 characters; at least two done items, each
  checkable (a backtick, a digit, a path, or a word such as "exits 0",
  "zero", "listed"); no vague words ("better", "properly", "as needed") in
  the task or the done items; at least one `$` command under `## Evidence`,
  the same contract the worker report uses; a procedure that runs
  `/supervisor:triage` and never names `general-purpose` (pinned to Sonnet but
  inheriting the session's effort, observed 2026-09-02); and the same
  8000-character cap as the consult brief. The template does not pass its
  own check, so an unfilled brief cannot be handed off.

What the lint cannot do: judge whether the evidence command is the right
evidence, whether the out-of-scope list is complete, or whether an
assumption is true. It refuses the brief shapes that predictably waste a
worker; the user reads the printed brief for the rest.

### Three operating modes

- **Fable conducts.** The session is Fable; the hooks stop it from doing the
  cheap work. Right for design sessions where the value is in the thinking
  and the tool output is small.
- **Fable consults.** The session is Opus or Sonnet; `supervisor:architect` is
  Fable with `Read`, `Grep`, `Glob` and a brief. Right for long
  implementation runs. This is the cheaper mode by construction: the
  expensive model sees a brief instead of a transcript. The `consult` skill
  and the brief enforcement exist for it.

For unattended runs, Claude Code's own `--max-budget-usd` (print mode only,
documented) is the hard cap; the supervisor's gate is the interactive
equivalent and the ledger works in both. In the consult mode the gate still
binds: the architect's own spend is expensive-tier spend, and its tool calls
are gated on its own model, so a runaway consult closes on itself.

The third mode, `explore`, exists because rigor attaches to the first
push, not to the start of work. For a loosely defined question the session
keeps the protections that cost nothing (workers pinned, forks denied, spend
tracked and read out), drops the report contracts (prose is what exploration
produces), and turns the budget gate into a checkpoint: at the number the
hook denies exactly one tool call, with "ship, spike or drop" in the reason,
sets `explore_checkpoint` in the ledger, and does not deny again. A wall had
blocked its own escape hatch in the field; a checkpoint hands the decision to
the human and gets out of the way. `supervisor.py mode` writes the mode the
way `budget set` writes a budget: per project in the user's file, or at the
user's top level; a project file may only set `enforce`. `/supervisor:explore`
frames the question and routes the exit; `/supervisor:brief` switches back to
`enforce` as its first step, because a brief is the first durable act.

### Supervised headless workers

Checked against the docs on 2026-09-03: a hand-spawned subagent that hits
an API error is marked failed and must be resumed by hand; a headless
`claude -p` run retries retryable errors itself and emits `api_retry`
events; fan-out is documented as a loop over `claude -p` with
`--allowedTools` and worktrees; and Anthropic's own multi-agent system
passes lightweight references back to the orchestrator and resumes from
checkpoints rather than restarting. `run-level` is that shape in one
command: one `run-worker` per slice of a plan level, in its own worktree
(`.supervisor/wt/<plan>/<id>`, branch `<plan>/<id>`; namespaced by plan so two
plans that reuse a slice id never share a checkout, and an existing directory
is reused only when it is on that branch), at most `LEVEL_PARALLEL` at
once, up to `LEVEL_RETRIES` outer retries with doubling backoff when the
process died on something `TRANSIENT_RE` recognises (overload, rate limit,
5xx, connection reset), and never a retry on anything else, because that
would spend the budget on the same failure; a retry runs under the budget
remaining for the slice within that invocation, never a fresh cap, so one
invocation can cost a slice at most its cap; an attempt whose cost the CLI
did not report (a timeout, unreadable output) is charged the whole cap it ran
under and marked `cost_assumed`, except a transient death, which happens
before the work and is charged nothing so it can be retried; the allowance
and the cap are per invocation,
the index keeps the cumulative count. Every attempt updates the index under
`.supervisor/runs/<plan>/level-N.json` and writes its own report file; a rerun
skips a DONE slice only while the digest of its spec is unchanged, and `runs`
prints the table, naming an unreadable index rather than hiding it. An
exception inside one slice fails that slice and the level goes on. The first
worktree add appends `.supervisor/` to the repository's `.git/info/exclude`,
so the checkouts never appear as untracked content in the parent. The worker runs with `--output-format json`, so
cost and session id are recorded per slice and a PARTIAL worker can be
continued with `run-worker --resume <session>`. Not `--bare`: bare mode
needs an API key, and this plugin runs on subscription login.

What the conductor sees is one line per slice and a summary; the reports
are files. That is the "lightweight references" rule applied.

The docs also recommend dynamic workflows over hand-spawned subagents for
many-agent work ("dozens to hundreds of agents per run"); the local review
gate as a Workflow is a separate task. `run-level` is for the implementation
levels, where each worker needs a checkout, a budget cap and a report file.

### The spec gate, and where worker dollars show

Field feedback from a real run (2026-09-03): one spec bundled investigation,
an upgrade, a regression check, new tests and quality gates, and the worker
ran out of turns; another asked the worker to find a cache directory the
conductor could have resolved in a second; and two headless workers' spend
never appeared on the budget line. The split rule and the resolve-first rule
were prose. `spec check` makes them a script: an empty spec or one over the
size cap stops the dispatch, and a spec that mixes three or more kinds of
work (a keyword heuristic over the goal, files and definition of done: it
catches the common wordings, not every phrasing), has more than six done
items or five files, or asks the worker to find a value is warned about, by `spec check` itself and by `run-worker` and
`run-level` before they spawn. Headless workers are their own sessions, so
the ledger never sees them; `worker_spend` sums the run indexes under
`.supervisor/runs`; the readout and the status line show it as `workers $`,
and `status` as a `Headless workers` line. `run-level --setup` runs one command in each new worktree,
because a worker without the project's environment fights the editor's
type checker instead of doing the slice.

## The worker path (2026-12-14, roadmap#193)

A field report from a day of orchestration (44 delegated runs): every spawn
used a generic agent type although specialists were installed; two of the
last three implementers hit their turn limit with the work done and the
report missing; no spec was run through `spec check`, because spawns went
through the Agent tool rather than `run-worker`. Four additions, all of
them advice (one line of `additionalContext`), none of them a pin or a deny:

- **Routes and `agents`.** An agent file may carry
  `<!-- supervisor-route: role=implement|review paths=<fnmatch,...> -->`
  in its body; a malformed line is ignored. `supervisor.py agents [--json]`
  lists every agent file the engine can find (this plugin, every plugin the
  install registry or the checkout names, the project's and the user's
  agents; first directory wins, as in `declared_model`), routed first, with
  model, effort, maxTurns, role, paths and the description's first sentence,
  sanitised and capped.
- **Specialist suggestion** (PreToolUse on `Agent`). A generic spawn
  (`general-purpose` or none, `supervisor:worker`, `:implementer`,
  `:senior-implementer`, `:reviewer`, or their bare names) whose prompt names
  a path a routed agent of a fitting role claims gets one line naming it,
  once per specialist per session (ledger `suggestions`, which also records a
  later spawn of that specialist as converted; `status` shows both counts).
  Path tokens are narrow: a `/` or a known source extension, wrapping and
  `:line` stripped, URLs skipped, the first 64 in the first 20,000
  characters. A deny gets no line; the line composes with a pin's
  `updatedInput`. `suggest_specialists` turns it off; a project may only
  turn it off, because less injected text is the tight direction.
  PreToolUse `additionalContext` is "added to Claude's context alongside the
  tool result" (hooks reference, fetched 2026-12-14), and in the field run
  below the line was written to the transcript before the Agent result and
  first sent to the model on the request after it: the conductor reads it
  once the worker has returned, so it steers the next spawn, not the one it
  fired on.
- **Turn countdown** (PreToolUse inside a subagent: the input carries
  `agent_id` and `agent_type`, hooks reference). For an agent type whose file
  declares `maxTurns`, the engine counts its own PreToolUse calls per
  `agent_id` (ledger `turns`) and warns once at 75% and once at 90%. Tool
  calls made in parallel share one model turn but each fires the hook, so
  the count can run ahead of the real turn count: the warning comes early,
  never late, which is the safe side. The agent file is read on the first
  call per agent id; every later call is a dict lookup (measured: about
  1 µs in process; +2 to 3 ms wall per hook call against the previous
  engine, the cost of compiling a longer script).
- **Spec check at spawn time** (PreToolUse on `Agent`). A prompt that names
  an existing file under `.supervisor/specs/`, or a `*.md` path with the
  word "spec" among the six words before it, gets the existing spec check
  run in process; errors and warnings come back as one capped line, once per
  (session, path, content hash). Never a deny here; `run-worker` keeps its
  hard stop.
- **Turn-limit stop** (PostToolUse on `Agent`). A foreground spawn that
  returned at its limit is recorded (ledger `turn_limit_stops`) and the
  conductor is told, once per worker, to resume that same agent with
  `SendMessage` for its report only, not to re-spawn it. Matched only on
  the shape below; a result without report headings is not evidence,
  because a worker that hands its report back through `SubagentHandback`
  returns only a note (hooks reference, fetched 2026-12-14). Background
  workers report the same stop through a task notification, which no
  PostToolUse sees; nothing covers that case yet.

Known limits of the worker path: a plugin that is installed (in the
registry, the checkout or the version cache) but not enabled in the session
can still be suggested, and spawning it then fails with an unknown agent
type, because the engine reads no enabled-plugins setting. The `turns` table
keeps its newest 200 agent ids and evicts by insertion order, so in a
session with more than 200 workers a still-running worker's row can be
evicted, its count restarts at 0, and its 75% and 90% warnings fire again.
A spec named in a spawn prompt is read only when it is a `*.md` regular
file that resolves, symlinks followed, inside the session's directory.

What dormant means changed with this: a dormant session still gets no pin
and no denial, but it does get these one-line suggestions and warnings (the
turn-limit advice excepted, which follows the existing PostToolUse rule:
silent when dormant, recorded without advice in observe). The SessionStart
dormant line and the `/supervisor:off` line say so.

Every part fails on its own: an exception is logged and costs only its
line, never the hook's decision.

## Dead workers (2026-09-04)

Measured across every subagent transcript on one machine (22 project
directories, 2026-08-24 to 2026-09-04): 335 subagents, 13 died on an API
error (202 USD of the 3,542 USD all 335 cost at list price), and 6 of those
13 died on a usage limit (178 USD, one agent alone 164 USD). Separately, 61 Sonnet workers ran at `xhigh` effort (162 USD)
because a bare `general-purpose` spawn is pinned to Sonnet by the model-pin
guardrail but still inherits the session's effort — there is no matching pin
for `effort`. The `SubagentStop` report-contract send-back, by contrast, is
not where the spend goes: 3 in total.

Two changes follow from those numbers. A bare `general-purpose` spawn now
routes to a new agent, `supervisor:worker` (Sonnet, medium effort, every tool,
no report contract), closing the effort gap the 61 workers above show for a
spawn that carries no spec to hold a report contract against. And a worker's
death is now read by the hook and reported to the conductor in the same
turn: a transient API error is a retry-once signal (wait, then re-spawn with
the same spec), a usage-limit death is a switch-tier signal (the hook denies
further spawns onto that model for the rest of the session). No hook runs
on a background task notification, so a death that arrives that way is
covered by the policy text instead: the conductor treats the same phrase,
"Agent terminated early due to an API error", the same way. `supervisor.py
status` lists the dead workers.

Field-verified 2026-09-04 on Claude Code 2.1.260: a `PreToolUse`
`updatedInput.subagent_type` rewrite is honoured — a `general-purpose` spawn
ran as `supervisor:scout` on Haiku, shown by both `subagent_stats.by_type` and
the subagent's own transcript.

The advice goes out on both channels a PostToolUse hook has: `hookSpecificOutput.additionalContext`, which the hooks reference describes as "added to Claude's context alongside the tool result" (checked 2026-09-04), and `systemMessage`, which is shown to the person. The first review round of this change had it on `systemMessage` alone, which the model never reads.

Not verified: the `tool_response` shape of a failed foreground `Agent` call.
The hook matches the exact phrase above, only when it opens the response and
the response is one message long, and is a no-op on anything else: a worker
that finished and merely quotes the phrase in its report is not a death.

Known limit: a plan-wide session limit is recorded against the model that was
running, so only that family is denied. When the plan itself is out, the
conductor's own calls fail the same way and the wall is visible without the
guard; recording it against every family would deny the cheap tiers on a
per-model limit, which is the common case.

## py-testing: what it is and is not

Five skills that follow the authoring rules the org already uses (third
person descriptions with the words a person would type, under 150 lines,
references one level deep with a contents list, one home per fact, sources
and fetch dates at the end, silence of the docs stated rather than papered
over). The content was researched from official docs on 2026-09-02; two
things the docs do not say are labelled as this repo's conventions (tiers as
directories) or as maintainer-endorsed rather than documented (the async
savepoint recipe).

The `untangling-test-suites` workflow is the reason the plugin exists: a
large unmerged suite is decomposed from facts a script produced, not from a
model reading three hundred files. `scripts/inventory.py` is stdlib `ast`,
deterministic, tested, and reports the things a decomposition needs
(shadowed fixtures, duplicated tests, unregistered markers, shared fixtures,
a first cut of slices with one command each).

`test-implementer` preloads the four stack skills so a Sonnet worker knows
the recipes without the conductor explaining them, and it is held to the
supervisor's report contract by the same hook.

## prod-readiness: the same shape, applied to security

The third plugin follows the supervisor's economics. The expensive part of a
security review is reading code, so `readiness.py` reads it once and emits
a table: nineteen checks, each `pass`, `fail`, `review` or `skip`, with
`path:line` and a rule name and never the matched text. A Sonnet `scanner`
runs it and the installed external tools and returns the bounded summary;
an Opus `auditor` judges only the `review` rows and answers with failure
scenarios or clears them; the conductor reads two tables. Checks that need
running code (a create-then-poll flow that fails silently, a vendor key
mode) are written as tests in the references and delegated as slices.

The catalogue is twenty-five check classes from a real hardening pass of a
partner-facing API sample app, delivered generalized: no company,
product, vertical, hostname or identifier appears in it or in anything
built from it, and the two config-driven checks (credential and identifier
shapes) ship disabled with placeholders because their real patterns belong
to the organization that owns them. Order is observed impact, so a partial
run covers what mattered most. External scanners run only if already on
PATH and are summarized to counts; the plugin installs nothing and the
dependency audit still passes.

## signoff: reconciling coverage against what the app does

The seam is a Playwright JSON report on one side — `--list --reporter=json`
for what the suite claims to test, a run's `--reporter=json` for what
passed — and a `@tile:` claim on the other: a tag in a test's title, a
`tag:` list entry, or a static `{type: "tile", description: "<id>"}`
annotation passed to `test()`. Each claim is matched to a tile: a mined
rule, a screen rendered for a role, or an error state. `plugins/signoff/formats.md`
is the one home for every id and file format the plugin reads or writes,
decided in konyklabs/roadmap D-009; nothing else restates it.

Two artifact homes, not one. `.qa/*.json` (`map.json`, `routes.json`,
`rules.json`, `tests.json`, `tiles.json`) is working state a script writes
and reads and a person never hand-edits, gitignored the way `.readiness/`
is. `testcases/` is durable, human-authored Markdown, committed the way
source is. The tile is the unit the whole plugin reconciles on: the map,
the mined rules and the listed tests each reduce to tile ids upstream, and
a case, a coverage row and a gap each name one downstream.

Field-tested against Playwright 1.5.x (`plugins/signoff/tests/fixtures/playwright-list.json`
and `playwright-run.json`, captured 2026-09-04): `--list --reporter=json`
emits the run report's shape with every test `skipped` and `results: []`;
`tags` carry no leading `@` (`tile:auth.sign-in.valid-password`, not
`@tile:...`), so a tag matched from `tag:` has to be compared without the
`@` while a tag given in the test's title keeps it, because it never leaves
the title string; `file` is relative to `config.rootDir`, not to the
working directory or the config file's own location; an annotation pushed
at run time (`test.info().annotations.push`) appears only in a run report,
never in a list, so a claim that must be visible before any test has run
has to be a tag or a static annotation, never a runtime one.

Test cases are Markdown, not YAML: the standard library carries no YAML
parser and this plugin adds no dependency to get one, so the fixed skeleton
in `formats.md` is read line by line instead of parsed as structured data.

### What is not yet built

`tiling-coverage` (`tests.py`, `tile.py`), `recording-test-cases`
(`cases.py`) and `signoff-report` (`report.py`) are deterministic scripts
with no judgment call in them, and are fully built — this is signoff build
A, konyklabs/roadmap#120. Three things are not: nothing writes
`.qa/map.json` (`exploring-app`'s `mapcheck.py` validates a map, it does not
produce one), nothing writes `.qa/rules.json` (there is no `mine` skill
directory at all yet, not even a placeholder), and nothing writes test-case
prose from a tile on its own (`recording-test-cases` lints and exports
cases the conductor wrote from a tile). Explore and mine are one build
(build B, konyklabs/roadmap#121). Filling the gaps is the next (build C,
konyklabs/roadmap#122): a spec per uncovered tile handed to a cheap worker
under the supervisor's delegate flow, a TypeScript Playwright skill so the
worker is competent on either stack, and the new test tagged with its tile;
the cases stay with the conductor. The plugin carries no agents yet.

## terrain: infrastructure, the same shape (2026-09-08)

The fifth plugin applies the pattern to OpenTofu on AWS, where the gap
showed differently: review rounds on infrastructure changes kept finding
rudimentary problems on the fourth and fifth pass. Two mechanisms, both
addressed:

1. The org's shared lens rules exclude anything a linter catches and tell
   the lens not to run tools. Where nothing in the pipeline runs validate,
   tflint, trivy or checkov, that class is nobody's. `preflight.py` runs
   whichever of them are on PATH and reduces them to counts and
   `path:line rule`; a missing or broken tool is a `skip` row.
2. The traps that break at apply time or silently in production are caught
   by no linter. `hcl_checks.py` covers twelve of them structurally (a mask
   that blanks strings, comments and heredocs; top-level attribute lookups
   only; no HCL evaluation, so an expression is left alone rather than
   guessed). `plan_summary.py` turns `tofu show -json` into a table and
   exits 2 on any destroy, replace or forget not named on an allow list
   matched against the raw address.

**The baseline the checklist order comes from.** A 284-line synthetic
root module (Fargate service behind an ALB, SQS-triggered Lambda, two
buckets, IAM) with 34 planted defects, kept as
`plugins/terrain/tests/fixtures/planted-stack/` with its answer key.

| check | catches, of 34 |
|---|---|
| `tofu validate -json` (1.12.6) | 0 errors; 3 deprecation warnings, `valid: true` |
| tflint 0.64.0 + aws ruleset 0.44.0 | 5 |
| trivy 0.74.0 config | about 5, among 23 findings |
| checkov 3.3.16 | about 5, among 36 findings |
| the four together | 12 |
| `hcl_checks.py` | 14, pinned by test, zero on the corrected form |
| Sonnet, no skill, a lens-shaped prompt with a required failure scenario | 20; missed the log group never created, `ignore_changes` with a pipeline deploying, `source_code_hash`, the ALB in private subnets |
| Opus, same prompt | 45 findings, about 31 of 34 |

The reading that shaped the skills: a model given a lens-shaped mandate
already does well on this material; the rounds that miss rudimentary
problems are missing the preflight and the mandate, not model knowledge.
`reviewing-tofu` orders its nine classes by what the Sonnet baseline
missed, and its "not findings" list is the trivy/checkov noise measured
above. The real review comments from those rounds, read locally, are the
input that would replace the guessed ordering; that has not happened yet.

**References carry patterns, not catalogues** (Oleg, 2026-09-08): live
argument-level docs come from Context7 or the raw provider markdown pinned
to the lockfile version. The one table a check needs (Fargate CPU to
memory) lives in the script beside the check.

**Local review round on the plugin itself**: deep, broad and adversarial
lenses on the first commit returned 30 findings; the blocking ones were a
`forget` action exiting 0, validate diagnostics' free text reaching the
table, sanitizers that no test exercised, unsanitized file names in the
structural checker, and skill script paths that did not resolve when
installed. All fixed with a test each or a documented change; the
dispositions are in the pull request body.

## Digest freshness, enforced (2026-09-29)

The workspace's skills strategy has said since the first skills that a skill
depending on external documentation keeps a dated digest in `references/`
and re-fetches it after 14 days. On 2026-09-29 every digest in the
repository but one (reflect's, two days old) was between 21 and 27 days
old, and only one skill said how to reach live docs at all. A rule with no
check is a wish; `scripts/digests.py` is the check, its own command and its
own CI job (not a step of `validate.sh`, so a stale digest is one red job
with its own name, and the dependency audit still runs).

What it judges: every `plugins/*/skills/*/SKILL.md` and `references/*.md`.
A marker is the words `fetched YYYY-MM-DD` in any case next to a source; a
file with several is as old as its oldest, because every source in it must
be fresh; a claim the note says was not re-read is labelled in the same
sentence, which is the honest form and what a lens reads. A references
file must carry a marker or the comment `<!-- no external sources: why -->`
(the prod-readiness checklists distilled from the repository's own
hardening pass, the brief and spec templates); the phrase in prose does not
count, a nested file is still scanned, and a SKILL.md with a Sources
section and no date is missing, not `none`. Stale, missing or malformed
exits 1.

What it cannot judge: whether the re-read happened. A bumped date is the
cheapest possible edit, and nothing in a script distinguishes it from a
refresh. The refresh procedure (README, Development) therefore leaves a
trail a lens can check: the PR that bumps a date carries the delta report
(each claim confirmed or changed, with its URL), as the 2026-09-29 PR that
introduced the check does for the nineteen files it re-dated.
## ts-testing: the py-testing shape for TypeScript (2026-09-29)

The org's TypeScript side (the site, vendorfake's TypeScript, tooling) had
an `impl-ts` agent and no skill behind it. `ts-testing` mirrors
`py-testing`: two skills of patterns and traps with dated references, and
a Sonnet implementer with both preloaded. The facts were fetched the day
the skills were written, and two of them would have been wrong a month
earlier: Vitest 5 (2026-09-03) clears mocks between tests by default and
fails an unawaited async assertion; TypeScript 7 (2026-07-08) is the
native compiler with no programmatic API until 7.1, and 6.0 changed the
defaults (`strict`, `types: []`, `baseUrl` deprecated) under every config
that relied on them. The dated markers are what roadmap#156's digest check
reads, so those facts cannot age silently once it lands. No preflight script: `vitest run` and `tsc --noEmit` are
the deterministic checks, and the skills say when a green run proves
nothing (a Vitest run type-checks nothing on its own).
## github-actions: the terrain shape for CI workflows (2026-09-29)

The org runs on GitHub Actions (a reusable review gate, release-please,
title lint, OIDC deploys) and had no skill for it. The traps are the ones
reviewers find late in every CI review: an action pinned to a mutable tag
(CVE-2025-30066 rewrote every tj-actions/changed-files tag), a fork's head
checked out under `pull_request_target`, a PR title interpolated into
`run:`, a token holding more than the job uses, a cache prefix shared across
trust levels, a deploy job the next push cancels. `github-actions` mirrors
`terrain`: a deterministic preflight, a review lens with an Opus agent,
and docs-first authoring references with dated digests.

`preflight.py` parses workflow YAML with a line-oriented indentation
scanner (no PyYAML: the repository ships nothing but the standard library)
and never evaluates an expression. It runs `actionlint` and `zizmor` when
they are on PATH, reduced to counts and `path:line tool/rule`, and eleven
structural rules always; five are blocking (`uses-unpinned`,
`permissions-write-all`, `pull-request-target-checkout`,
`expression-injection`, `secrets-inherit-external`) and exit 2, and so is a
file the scanner could not fully parse: it fails closed rather than passing
what it did not read. A job that calls a reusable workflow is exempt from
`timeout-missing`, because a caller job takes no such key. The org's own
reusable-workflow callers at `@main` are exempt from `uses-unpinned` by
default (the org's callers ride `@main` on purpose, so the gate's
anti-tamper check can compare them with the default branch); any other
prefix is exempt only when told (`--allow-unpinned`), and the tension with
release-please at `@main` is roadmap#159's to settle.

**The baseline.** A five-workflow fixture with sixteen planted defects and
one clean workflow, kept as
`plugins/github-actions/tests/fixtures/planted-workflows/` with its answer
key; the tests parse the key, so it is the contract. On 2026-09-29 the
structural rules reported all sixteen; `actionlint` and `zizmor` were not
installed on the authoring machine, so their rows were `skip` and their
parsing is covered by stubbed JSON only. Run on the org's own `.github`
repository the same day, the preflight found 32 tag-pinned actions
(`actions/checkout@v6`, `anthropics/claude-code-action@v1`) across the
reusable workflows, four workflows with no top-level `permissions`, seven
jobs with no timeout, two release jobs with no `concurrency`, and one
`inputs.*` inside `run:`; filed as roadmap#159, not fixed here.

## vendorfake: the consumer side of a public fake (2026-10-29)

vendorfake's own `AGENTS.md` serves a contributor; a consumer had only its
docs, and wiring a fake into compose by hand means finding the working order
by trial. That order is now three skills: `adopting-vendorfake` (fit check,
an image from the release archive so the building machine needs no checkout
or token, the redirect pin, seeded settings, one journey with two red runs,
the request log as oracle), `testing-against-vendorfake` and
`extending-vendorfake`; argument-level facts come from `vendorfake explain`
when installed, else the tagged docs. `fit_check.py` is a by-hand fit check
as a script over two local files (`vendorfake routes --json` and the
consumer's calls): fit, method mismatch or missing, exit 1 on any gap and 2
on a malformed or empty inventory. No agent: the consumer's language and
framework are unknown, so a pinned worker would still need its stack skills.
The adopting eval scaffolds a generic consumer (files only) so the
cold-session claim has something to wire.

The plugin names the vendors vendorfake models and vendorfake itself, which
`CLAUDE.md`'s Cleanroom bullet does not yet allow. The decision is a
carve-out: a vendor named to describe a publicly documented API, and the
open-source tool a plugin exists for, are technology names, as vendorfake's
`AGENTS.md` says and as `terrain` (AWS) and `github-actions` (GitHub)
already assumed; a consumer stays generic. Writing it into `CLAUDE.md` is a
guard-rail change, which a session does not commit, so the hunk travels in
roadmap#180 and the PR body for Oleg to apply, and the plugin does not merge
before `CLAUDE.md` carries it.

## What was verified in the field, and what was not

Captured with `SUPERVISOR_DEBUG=1` (the engine appends every raw hook input to
`hook-inputs.jsonl` in the state dir) on 2.1.258:

- `transcript_path` is always the session transcript, also on events fired
  inside a subagent; the subagent's own file arrives only as
  `agent_transcript_path` on `SubagentStop`. The engine maps either form to
  the session file regardless.
- `agent_type` for a plugin agent is namespaced: `supervisor:scout`. The
  contract lookup strips the prefix.
- `SubagentStop` carries `last_assistant_message` and `stop_hook_active`;
  the engine prefers the message over re-reading the transcript.
- `effort` and `model` were **absent** from every hook input, although the
  docs list them. The engine takes both from the transcript instead
  (`effort` is recorded on each assistant line; `message.model` on each
  message) and only uses the hook fields when present.
- A `supervisor:scout` report in a real session met its contract
  (`## Findings` with path:line) and passed `SubagentStop` without a block; a
  `supervisor:implementer` report met the worker contract the same way.
- `agent_id` in hook input equals the suffix of the subagent's transcript
  filename (`agent-<id>.jsonl`), which the budget gate relies on to look up
  a worker's own model.
- `updatedInput` on `PreToolUse` takes effect without a `permissionDecision`
  (the rewritten spawn ran on Sonnet), so the rewrite does not approve
  anything.

Field-verified 2026-12-14 on 2.1.346, one `claude -p` run with
`--plugin-dir` on this worktree and `--setting-sources project` (the init
event listed exactly one `supervisor`, `supervisor@inline`), `--model haiku`,
$0.007, a project agent `route-probe` with a route for `probe_*.py` and
`maxTurns: 4`:

- The suggestion reached the conductor's transcript after a
  `general-purpose` spawn naming `probe_1.py`: "supervisor: a specialist is
  installed for this: route-probe (matches probe_1.py). …".
- Inside the worker, PreToolUse carried `agent_id` and
  `agent_type: "route-probe"`; the 75% line arrived at call 3 and the 90%
  line at call 4, in the worker's own transcript. The worker read it and
  replied that it would not write a report file because its environment
  forbids report files: the warning's wording is advice, not a mechanism.
  The wording now says "if you were given a report path, update that file;
  otherwise make your next message the finished report", so it no longer
  asks a worker without a report path to write one.
- A foreground worker stopped at its limit returns `tool_response` with
  `status: "completed"`, a `turnLimit: {"turns": N, "note": …}` object,
  and a first content block opening "NOTE: this agent stopped at its N-turn
  limit before finishing. The text below is PARTIAL output; …". Background
  task notifications in this machine's transcripts (24) carry the same
  sentence in `<result>` with the summary "stopped at its N-turn limit
  (partial result; SendMessage to task-id to continue)".

Not verified:

- The turn-limit advice in a real session: the verification run was
  dormant, where PostToolUse advice is off; unit tests cover it.
- `claude plugin eval` is early access and not enabled on the authoring
  account. The eval cases follow the embedded early-access layout and have
  not been run.
- `skills:` preloading in `test-implementer` is documented; whether plugin
  skill names need the `py-testing:` prefix there was not tested. The
  validator accepts the bare names.
- A `SubagentStop` block in the field: every worker spawned during testing
  reported compliantly, so the block path is covered by unit tests only.
- Prices were taken from the Claude API skill's table (cached 2026-06-24)
  and the Fable 5.1 migration notes, not from the live pricing page.
  2026-12-14: every row was checked against the live pricing page; see
  "Price table refresh (2026-12-14)".
- The brief skill's `model: sonnet` override across the `AskUserQuestion`
  round-trips within one turn: the docs say the override applies to the
  invoking turn and are silent on whether a question round-trip ends it.
- `AskUserQuestion` behaviour in `-p` mode, which is where an eval would
  run the brief skill.
- The `brief-writes-file` eval case, like the others, has not been run.

- The explore checkpoint's deny-once behaviour in a real session: unit
  tests cover the flag and both calls; no session has yet reached its
  budget in explore mode.

- `run-level` under a real API overload: the retry path is covered by a
  fake `claude` that dies with a 529 on its first call; no real overload has
  been observed through it yet. The worktree and index paths were checked
  with a real `claude` on a two-slice plan; the run record is on
  konyklabs/roadmap#97.

## Rejected

- **A CLAUDE.md-style rules file in the plugin.** Not loadable from a plugin.
- **Environment variables instead of the hook** (`CLAUDE_CODE_SUBAGENT_MODEL`,
  `_FORCE`). They work and the engine honours them, but they are per-shell,
  invisible in the session, and cannot express "expensive spawns need a
  brief" or a budget. The hook is per-project, visible every turn, and
  records what it did.
- **Bash hooks.** Not testable at the granularity the budget and contract
  logic needs.
- **One plugin.** Would couple the Python skills to the supervisor's release
  cadence and make the next domain a fork instead of a sibling.
- **Enforcing the report contract on every agent.** Foreign agents (org
  roles, project agents) have their own contracts. Plugin agents arrive
  namespaced (`supervisor:scout`, verified) and are governed when their
  namespace is in `contract_namespaces`; a bare agent type is a project or
  user agent and is governed only if listed in `govern_bare_agents`.
