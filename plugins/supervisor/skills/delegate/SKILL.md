---
name: delegate
description: Hands one slice of work to a cheap worker the right way — a written spec with the files, the definition of done and the tests to run, the matching specialist or supervisor agent, and the check of the returned evidence. Use when a slice in an expensive-model session is worth handing off (it runs in parallel, would flood the context, is spec-able and bigger than about three files, or needs an independent review) and before spawning any worker.
---

# Delegate

A worker on Sonnet implements a good spec about as well as the expensive model
would, at a quarter of Fable's price. A worker with a vague prompt produces a
wrong thing at the same price, and the conductor then pays full price to sort
it out. The spec is where the saving is made or lost.

## 1. Write the spec

Use `references/spec-template.md`. Save it to `.supervisor/specs/<slug>.md` in
the project (add `.supervisor/` to `.gitignore` or `.git/info/exclude` once) so
the reviewer can read the same spec and a retry does not start from memory.

Every spec has:

- **Goal**: one sentence, the observable outcome.
- **Files**: the files to change and the files to leave alone. A worker may not
  touch anything outside this list without reporting PARTIAL.
- **Definition of done**: checkable statements. "Tests in `tests/api/` pass
  under `pytest -q tests/api`" is checkable; "API tests are clean" is not.
- **Tests to run**: the exact commands.
- **Decisions already made**: the choices the worker must not re-open, with
  the reason in one line each. This is the section that stops a capable model
  from "improving" the design.
- **Out of scope**: what looks adjacent and is not wanted.
- **Skills** (optional): `Skills: <names the worker should load>`. Name one
  whenever you know it applies, rather than leaving the worker to match it.

Keep it under a page. A spec that needs more is two slices. Paths and values
in the spec are exact: a directory, a pin, a config value the conductor can
resolve in one command is resolved before the spec is written, never handed
to the worker as "find X". Then check it before dispatch:

```
python3 "${CLAUDE_PLUGIN_ROOT}/bin/supervisor.py" spec check .supervisor/specs/<slug>.md
```

It refuses a spec over the size cap and warns on three or more kinds of work
(a keyword heuristic; the split rule still applies to what it lets through),
more than six done items or five files, or a "find X". `run-worker` and
`run-level` print the same warnings as `SPEC WARNING` lines.

## 2. Pick the worker

`python3 "${CLAUDE_PLUGIN_ROOT}/bin/supervisor.py" agents` lists every
installed agent with its route (the file shapes it is for). A specialist
whose route matches the slice's files takes it; otherwise the triage tier:

| tier | agent |
|---|---|
| look-up | `supervisor:scout` (Haiku, medium; path:line only) |
| execution | `supervisor:implementer` (Sonnet, medium) |
| hard, or Sonnet failed once | `supervisor:senior-implementer` (Opus, high) |
| review | `supervisor:reviewer` (Opus, medium; findings JSON) |
| no evidence contract | `supervisor:worker` (Sonnet, medium) |

Spawn with `subagent_type` set to the agent and no `model` argument; the
agent pins its own model and effort. For slices that run in parallel, pass
`isolation: "worktree"` so each has its own checkout; the conductor merges.
`fork` is denied by the hook, since it would carry the whole context onto
the expensive model.

The prompt is short: the spec's path, its goal in one line, and "Report in
the format your definition requires." The worker reads the code itself.

## 2b. Or run it headlessly, outside your context

For a slice that needs no back-and-forth, run the worker in print mode under
a hard dollar cap and read only the verdict line and the report file.

```
python3 "${CLAUDE_PLUGIN_ROOT}/bin/supervisor.py" run-worker --spec .supervisor/specs/<slug>.md --agent supervisor:implementer --budget 2 --state-dir "${CLAUDE_PLUGIN_DATA}"
```

The runner passes the spec, caps spend with `--max-budget-usd`, allows
only the tools a worker needs (`worker_allowed_tools` in `supervisor.json` to
widen), writes the report to `.supervisor/runs/`, checks it against the
contract, and prints one line: `VERDICT: DONE|PARTIAL|BLOCKED|NONCOMPLIANT
... report=<path>`. Exit 0 only on DONE.

For a whole level of a plan, do not loop by hand; the supervisor does it:

```
python3 "${CLAUDE_PLUGIN_ROOT}/bin/supervisor.py" run-level .supervisor/plan.json --level 1 --state-dir "${CLAUDE_PLUGIN_DATA}"
```

One worker per slice (spec at `.supervisor/specs/<id>.md`; the dollar cap is
per slice across one invocation's attempts, a retry runs under what is left),
each in its own worktree under `.supervisor/wt/<plan>/<id>` on branch
`<plan>/<id>`, a bounded number at once, a retry with backoff on an API
overload, one `VERDICT:` line per slice and a `LEVEL n:` summary. The index
under `.supervisor/runs/<plan>/` makes a rerun skip slices already DONE
(unless their spec changed), and `supervisor.py runs <plan>` prints it. Pass
`--setup "uv sync"` (or the project's equivalent) to run once in each new
worktree. A process ends with a verdict or a timeout. Read the report files
it names, never the workers' output.

## 3. Read the evidence, not the prose

When the worker returns:

1. `## Result` first. DONE, PARTIAL or BLOCKED.
2. `## Evidence`: is there a command, is there its output, does the output
   prove the definition of done? A summary line is proof; "tests pass" is not.
   The hook checks that evidence exists, not that it is the right evidence.
3. `## Changed files` against the spec's file list. A file outside the list is
   a finding even when the change looks right.

The hook's own check, for a pasted report or one from `.supervisor/runs/`:

```
python3 "${CLAUDE_PLUGIN_ROOT}/bin/supervisor.py" check-report <report.md> --contract worker
```

PARTIAL or BLOCKED means a question came back; answer it here. Under the
inline threshold (about three files, nothing to wait on), finish it here and
say so in the record; otherwise re-delegate with the spec amended.

## 4. Review with a different model

Spawn `supervisor:reviewer`; the brief's first line picks the mode:

- `Mode: diff` (default): any slice that changes behaviour; the spec path and
  `git diff` (or the worktree).
- `Mode: falsify`: a design note or claim list, before work is built on it.
- `Mode: false-failure`: new tests, before they are trusted as the done check.

It reports everything with a severity, and writes the JSON to the output path
when the brief gives one. `blocking` findings go back to the worker as a spec
amendment; `minor` and `nit` are the conductor's call. Re-review the diff
yourself only when the findings contradict the evidence.

## 5. Record

One line per slice somewhere durable (the driving issue, a plan file, a
commit message): slice, worker, result, evidence command.

## 6. When a worker dies

The hook says which kind. Transient (an API overload): wait about a minute,
re-spawn once with the same spec, then stop and record if it dies again.
Usage limit: the hook denies spawns onto that tier, so delegate elsewhere or
wait. Read what the worker left on disk (worktree, report file,
`.supervisor/runs/`) first; finish inline only what is under the threshold.
`run-level` retries headless workers with backoff on its own.
