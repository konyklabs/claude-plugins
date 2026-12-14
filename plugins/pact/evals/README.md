# Evals

Cases for `claude plugin eval`, in the layout the vendorfake evals use
(`<case>/prompt.md` with frontmatter, `<case>/graders/*.md`, and a
`case.yaml` naming the `scaffold_script` for a scaffolded case), with the
schema facts recorded there: `llm` graders take `focus`, not `target`, and
a tool a grader depends on must be in the case's `allowed_tools`. Written
2026-12-14 and **not run** (every run is a model call on the account);
validated for shape by `bash scripts/validate.sh` only. Grader intent is
stated in each grader file so it can be checked by hand.

```
claude plugin eval plugins/pact --runs 1 --max-cost-usd 5 --no-publish --trust-plugin --scaffold --allow-tools Bash Write Edit
```

Every case is scaffolded by its `fixture.sh`: a small generic "users"
service written into the current directory, no git, no network, nothing
executed. `consumer-new-endpoint` gets a client with a new method and no
test; `provider-state-handler` gets a FastAPI app and a pact file with
parameterised states; `preflight-duplicate` gets pact files, one with a
duplicate interaction description.

Each case carries one `tool_used: Skill` grader naming its skill: with-only
under the default ablation, a plugin-fired indicator rather than part of
the score. No scored grader reads the trace with a regex on a name the
skill mentions (the loaded SKILL.md lands in the trace and would satisfy
it); the preflight case checks the Bash tool input instead.
