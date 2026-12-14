---
name: sharing-pacts
description: Pact broker and pipeline decisions - sharing pact files with no broker, the open-source Pact Broker under Docker Compose, PactFlow - with publish, provider verification selectors, pending and WIP pacts, can-i-deploy and record-deployment, written so CI needs no rewrite when the broker arrives. Use for "pact broker", "can-i-deploy", "PactFlow", "publish pacts", "pact CI".
when_to_use: Wiring pact files into CI, choosing between no broker, a self-hosted broker and PactFlow, adding can-i-deploy or record-deployment, provider verification selectors, moving from artifacts to a broker.
---

# Sharing pacts

Nothing in this skill about a running broker has been run here: the
broker, `pact-broker-cli` and the selectors below are from docs, not run
here, until a broker run is recorded. The no-broker stage uses only what
ran (local sources).

## The no-rewrite rule

Code and CI written today must survive the move from no broker to a
broker to PactFlow as a configuration change:

- Broker access only through `PACT_BROKER_BASE_URL` plus either
  `PACT_BROKER_USERNAME`/`PACT_BROKER_PASSWORD` (basic) or
  `PACT_BROKER_TOKEN` (bearer, PactFlow only). pact-python's
  `broker_source(selector=True)` reads them when arguments are omitted; in
  pact-js, read them from the environment into `pactBrokerUrl`,
  `pactBrokerToken` and friends. No literals in code.
- Version is the git SHA; branch is the git branch. Every publish and
  every verification result carries both.
- Verification results are published from CI only, gated on the CI
  environment variable (`set_publish_options` in Python,
  `publishVerificationResult` in pact-js). The preflight flags an ungated one.
- Pin any GitHub Action by full commit SHA with a version comment; the
  workflow rules are in the github-actions plugin's `authoring-workflows`
  skill and are not repeated here.

## Stage A: no broker

Consumer job: run the consumer tests, upload `pacts/` as a CI artifact.
Provider job: download it, verify with `add_source("pacts")` (Python) or
`pactUrls` (pact-js), and fail unless the directory holds at least one interaction: a local
source with zero pacts, or an empty pact, verifies green (run on 2026-12-14 with pact-python 4.2.0).

What this stage gives up, all broker-computed:

- pending and WIP pacts: a new consumer interaction fails the provider
  build at once, instead of being reported without failing;
- consumer version selectors: you verify the files passed, not what is on
  main or deployed;
- `can-i-deploy`, environments and recorded deployments;
- webhooks that trigger provider verification on a changed pact;
- published verification results and the matrix.

Committing pact files into the provider repository also works and goes
stale; the docs' rule is to regenerate before every commit.

## Stage B: the open-source broker, locally

From the broker repository's README, not run here
(https://github.com/pact-foundation/pact-broker-docker):

- image `pactfoundation/pact-broker` (the official compose pins
  `3.2.0-pactbroker2.124.0`; pin a tag, never `latest`), with `postgres`
  (17 in the official compose); SQLite is "for quick-start and CI use only";
- `PACT_BROKER_DATABASE_URL` pointing at Postgres, and
  `PACT_BROKER_DATABASE_CONNECT_MAX_RETRIES` because Postgres starts slower;
- port 9292; publish it on loopback only (`127.0.0.1:9292:9292`) for local
  experiments, because basic auth is off unless
  `PACT_BROKER_BASIC_AUTH_USERNAME` and `_PASSWORD` are set;
- `PACT_BROKER_BASE_URL` on the server is an allow-list of the URLs it
  answers to; heartbeat at `/diagnostic/status/heartbeat`; the optional
  nginx TLS proxy in the official compose can be dropped.

## Stage C: PactFlow

The same CLI commands and environment variables, with `PACT_BROKER_TOKEN`
instead of a username and password (bearer auth is PactFlow only). What
only PactFlow has: bi-directional contract testing (a provider publishes
an OpenAPI document instead of running consumer pacts), AI test generation
and review, SSO, audit log, team and system-account admin. Moving from a
self-hosted broker means republishing contracts to the new URL; there is
no documented in-place migration (inference). Plans and limits change:
read the pricing page at the time, do not quote it.

## Pipeline shape (Stages B and C)

From the docs and the `pact-broker-cli` README, not run here.

Consumer, on every push:
1. Run the consumer tests; run `preflighting-pacts`.
2. `pact-broker-cli publish ./pacts --consumer-app-version $SHA --branch $BRANCH`.
3. `can-i-deploy --pacticipant <consumer> --version $SHA --to-environment <env>`
   (with `--retry-while-unknown` and `--retry-interval` to wait for
   verification), before every deploy.
4. Deploy, then `record-deployment --pacticipant <consumer> --version $SHA --environment <env>`
   (`record-release` where versions coexist, such as mobile).

Provider, on every push:
1. Verify with selectors `mainBranch`, `deployedOrReleased`, and
   `matchingBranch` for a branch pair. Not `latest`: it picks whichever build published
   last, so two concurrent builds race (per the docs).
2. Pending on, WIP since a fixed date, provider version = SHA, provider
   branch = branch; publish results from CI only.
3. `can-i-deploy` for the provider, deploy, `record-deployment`.

Plus a provider job triggered by the broker's
`contract_requiring_verification_published` webhook, which verifies the one
changed pact by URL with pending and WIP off.

The CLI is the Rust `pact-broker-cli`; the Ruby `pact-broker` client is
legacy and shares command names. Read its docs page for flags at the
installed version.

## Sources

https://docs.pact.io/getting_started/sharing_pacts.md,
https://docs.pact.io/pact_broker/advanced_topics/pending_pacts.md,
https://docs.pact.io/pact_broker/advanced_topics/consumer_version_selectors.md,
https://docs.pact.io/provider/recommended_configuration.md,
https://docs.pact.io/getting_started/versioning_in_the_pact_broker.md,
https://docs.pact.io/implementation_guides/cli/pact-broker-cli.md,
https://docs.pact.io/pact_broker/recording_deployments_and_releases.md,
https://docs.pact.io/pact_broker/webhooks.md,
https://docs.pact.io/pact_broker/client_cli/readme.md,
https://docs.pact.io/pact_broker/configuration/settings.md,
https://docs.pact.io/pact_nirvana.md,
https://github.com/pact-foundation/pact-broker-docker (README and compose.yml),
https://github.com/pact-foundation/pact-broker-cli (README: the `publish`,
`can-i-deploy` and `record-deployment` flags used above),
https://github.com/pact-foundation/pact-python/blob/main/docs/provider.md
and https://pactflow.io/pricing/; fetched 2026-12-14. The no-broker
empty-source behaviour was run on 2026-12-14 with pact-python 4.2.0 /
@pact-foundation/pact 17.1.4; nothing about a broker was run.
