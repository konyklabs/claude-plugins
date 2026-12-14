---
name: brief
description: Interviews the developer about a task with at most five structured questions and writes the brief the supervisor flow needs — task, checkable definition of done, evidence command, out of scope, decisions, assumptions, procedure — then lints it. Use before any non-trivial task in an expensive-model session, when a prompt is a sentence, or when asked to write a brief, a spec, or a definition of done.
argument-hint: [the task in one sentence]
disable-model-invocation: true
model: sonnet
effort: medium
allowed-tools: AskUserQuestion Write Bash(python3 *) Bash(mkdir *)
---
<!-- supervisor:arm enforce -->

# Brief

A run is judged against its brief, and a one-sentence prompt is not one. The
sentence says what the user wants; it does not say how anyone will know it
is done, what must not change, or which decisions are already made. Those
are the gaps a worker fills with guesses, and each guess is paid for twice:
once by the worker, once by the conductor sorting it out. This skill closes
the gaps with at most five questions, writes `.supervisor/brief.md` in the one
format the rest of the flow reads, and lints it with a script.

Typed as `/supervisor:brief`, this turn runs on Sonnet on purpose (plan mode,
auto mode or a model restriction can keep the session model; see Sources): the
interview follows a fixed rubric and the user supplies the judgment. The override lasts for the invoking turn and
the session model resumes on the next prompt, so the triage that follows is
not on Sonnet.

## 1. The argument

`$ARGUMENTS` is the task in one sentence. If it is empty, the first question
asks for it (free text, via "Other").

## 2. Skip the interview when the sentence is already a brief

If the sentence names the files, the check that proves it, and what must not
change (a one-line diff, in effect), do not interview. Write the brief from
it, put every field you inferred under `## Assumptions`, one line each, and
ask one confirmation question before saving.

## 3. Ground the questions in the tree

If the task names up to about three files, read them. If it names an area,
spawn ONE `supervisor:scout` before asking anything, for path:line facts: the
files involved, the tests that cover them, the command that runs those tests.
Questions grounded in the tree are the ones worth asking: in the Ambig-SWE
study a model that explored first matched the information gain of one that
asked at once with about half the questions.
The brief points at locations, not contents.

## 4. Rank the gaps

Five fields: the outcome, the check that proves it, the evidence command,
what is out of scope, the decisions already made. Score each twice:
uncertainty (does the sentence answer it?) and impact (would a wrong guess
waste a worker?). Ask about the highest products only. A field the sentence
answers is not asked about; a field where any answer is fine is assumed.

## 5. Ask

`AskUserQuestion`, one call per round, one or two questions per call, two to
four options each. The recommended option comes first and is marked
"(recommended)"; the user can always type their own. **Hard cap: five
questions in total.** Stop early when every field is answered, when the user
says "done" or "whatever you think", or when the cap is reached. On
"whatever you think", take the recommended option as the answer and move
on. Every gap not asked about becomes one line under `## Assumptions`,
written as the assumption made: the user can strike a line faster than
they could have answered a question.

## 6. Write

```
python3 "${CLAUDE_PLUGIN_ROOT}/bin/supervisor.py" mode enforce --state-dir "${CLAUDE_PLUGIN_DATA}"
mkdir -p .supervisor
python3 "${CLAUDE_PLUGIN_ROOT}/bin/supervisor.py" brief template
```

The first line ends explore mode if it was on: a brief is the first durable
act, and rigor starts there.

Fill the template it prints (the format has one home,
`references/brief-template.md`; do not reproduce it from memory) and `Write`
the result to `.supervisor/brief.md`. The slug is kebab-case from the task, at
most five words. Every done item must be something a script or a glance can
confirm: a command in backticks, a count, a path, a state that is zero or
green. The evidence block holds the command whose output proves the
definition of done, on a `$ ` line.

## 7. Lint

```
python3 "${CLAUDE_PLUGIN_ROOT}/bin/supervisor.py" brief check .supervisor/brief.md
```

`OK` or `NONCOMPLIANT` with one line per problem: a missing heading, a task
that is not one line, a done item nothing can check, a vague word, no
evidence command, a procedure without triage or one naming
`general-purpose`, a brief over the size cap. The procedure must not name
`general-purpose` at all, not even to forbid it: the check is a substring
match, and the plugin agents are the whole list. Fix each problem and
re-run, at most twice. If it is still NONCOMPLIANT, show the problems and stop; do
not hand off a brief the flow cannot use. The lint cannot tell whether the
evidence is the right evidence; that is the user's read of the printed
brief.

## 8. Hand off

Print the brief, then exactly:

> Brief saved to .supervisor/brief.md. Type /supervisor:triage to start; the table comes before any work.

Do not start triage in this turn: the turn is on the cheap model on purpose,
and the triage belongs on the session model.

## Sources

Fetched 2026-12-14 (first 2026-09-03). Claude Code best practices, "Brainstorm
with Claude first" (the heading was "let Claude interview you"): ask Claude to
interview you, it answers with multiple-choice questions, write the spec to a
file, build from it in a fresh session. spec-kit `clarify`: five questions at
most, one at a time, the top five by impact times uncertainty; each answerable
by a short multiple-choice selection or a few words. `AskUserQuestion` (Agent
SDK user-input page, "Limitations"): one to four questions per call, two to
four options each, not available in subagents, which is why this skill has no
`context: fork`; the Claude Code tools reference says the user can type their
own text through the `Other` row. A question stays open until answered unless
the user set `askUserQuestionTimeout` (`60s`, `5m`, `10m`, default `never`,
user or managed settings only); on expiry the dialog submits what was already
selected and Claude proceeds on its own judgment, so a "done" the user never
typed is possible and the assumptions list must carry what was not answered.
The timeout does not apply in background sessions, screen reader mode or
Remote Control. Skill frontmatter: `model:` is the model for the turn when
the user runs the skill with `/name`; when Claude runs the skill the session
keeps its model, and so it can in plan mode, in auto mode and under model
restrictions (`availableModels`), so the turn may run on the session model.
The docs are silent on whether the override survives the AskUserQuestion
round-trips within one turn; not verified here. Headless:
`--permission-prompts none` removes AskUserQuestion from the tool set, and
`dontAsk` denies it even when an allow rule matches; a `-p` run with no mode
set starts in Manual mode (v2.1.302 and later), where a call that needs
approval is denied, but AskUserQuestion's fate in a plain `-p` run is still
not stated directly, so assume the skill cannot interview there.
