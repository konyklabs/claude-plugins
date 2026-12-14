# Reviewing Pact tests

Contents: before the checklist · the checklist, in the order reviewers miss
it · what is not a finding · sources.

## Before the checklist

Run `preflighting-pacts` on the branch (after the consumer tests have
written the pact files) and paste the table. Its rows are settled: do not
re-report a duplicate description, a volatile literal or an ungated
publish as a finding. Your mandate is what a script cannot see.

Every finding is `{file, line, severity, summary, failure_scenario}`. The
failure scenario names the change or state and the wrong outcome (a
provider deploy that breaks the consumer, a green build that verified
nothing). No scenario, no finding. `blocking`: the contract can be wrong
or unverified while every build is green, or a credential leaves the
repository. `minor`: it works and is fragile.

## The checklist

1. **Does the test call the real client?** A raw `httpx`/`requests`/`fetch`
   call against the mock proves the mock, not the consumer. Scenario: the
   client changes its path; the pact still holds the old one; the provider
   verifies green; production 404s.
2. **Is every `executeTest` awaited (TS) and every interaction exercised
   inside `serve()` (Python)?** Scenario: an unawaited test can pass with
   exit 0 and write no pact (it fails only if a slower test keeps the
   worker alive); the provider stops verifying that endpoint.
3. **Can a failing test, a renamed interaction or a parallel run leave the
   wrong file?** Look for write-on-teardown regardless of outcome,
   `overwrite=True` with a per-test `Pact`, no per-session delete, a delete
   that every xdist worker runs, a session-scoped `Pact`. Scenario: a
   removed interaction stays in the pact and blocks a provider change no
   consumer needs.
4. **Are matchers on the fields the consumer reads, and only those?**
   Exact values where a type would do, or fields the client ignores, pin
   the provider. Scenario: the provider renames an unused field; the
   build breaks; the team turns verification off.
5. **Is any example value random or time-based?** Generators and `now()`
   make every run a new contract. Scenario: the broker sees a changed pact
   each build, re-triggers verification and never de-duplicates.
6. **Does the provider verify against a listening server with the same
   host?** An in-process mount does not exist; a `Verifier` host that
   differs from the transport fails before any request. Scenario: someone
   "fixes" the host error by skipping the test.
7. **Are state handlers named `state`, `action`, `parameters`, with
   `action` when `teardown=True`, and do they create exactly the data the
   interaction needs?** Scenario: a misnamed parameter makes CI hang for
   minutes then fail with no hint; a handler without `action` re-runs setup
   as teardown and leaks data into the next interaction.
8. **Is auth handled by a custom header or request filter, not by turning
   auth off in the app?** Scenario: the verified app is not the deployed
   app, and the contract passes with a header the real provider rejects.
9. **Does a verification failure surface its detail, and can a run with
   zero pacts be green?** Scenario: an empty artifact download verifies
   nothing and passes (local sources ignore `set_error_on_empty_pact()`).
10. **Is broker access env-driven, with version = git SHA, branch = git
    branch, results published from CI only?** Literal URLs, tokens or
    versions; `publishVerificationResult` or `set_publish_options` on a
    laptop. Scenario: a developer's local run marks a provider version as
    verified, and can-i-deploy lets a broken build out.
11. **Does the provider build use pending and WIP pacts, and selectors
    `mainBranch`, `deployedOrReleased` (and `matchingBranch` for
    feature pairs)?** Missing `deployedOrReleased` means what is in
    production is not re-verified. Scenario: a provider change passes
    against main's pact and breaks the version deployed today.
12. **Is there `can-i-deploy` before every deploy and `record-deployment`
    after?** Scenario: a provider deploys while a consumer in production
    still depends on the removed field.

## What is not a finding

Style of the builder chain, interaction ordering, test file layout, a
missing interaction for a scenario no consumer code handles (that is the
"what bug would be missed" rule working), or anything the preflight table
already lists.

## Sources

The red-flag list in the MIT-licensed pactflow-agent-skills reviewer agent
(https://github.com/pactflow/pactflow-agent-skills/blob/main/plugins/swagger-contract-testing/agents/pact-reviewer.md),
rewritten and extended with the traps run on 2026-12-14 with pact-python
4.2.0 / @pact-foundation/pact 17.1.4; https://docs.pact.io/consumer.md,
https://docs.pact.io/provider/recommended_configuration.md,
https://docs.pact.io/pact_broker/advanced_topics/consumer_version_selectors.md and
https://docs.pact.io/provider/handling_auth.md; fetched 2026-12-14.
