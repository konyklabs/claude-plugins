# Planted defects (answer key; reviewers never see this)

Run with `--tests contract`. Each line is `path:line rule — what was planted`.

- pacts/admin-users-api.json:1 parse-error — a pact-shaped file cut off mid-array: a `parse` review row, never a pass
- pacts/mobile-users-api.json:1 pact-spec-missing — no `metadata.pactSpecification.version` (no `metadata` at all)
- pacts/web-users-api.json:30 pact-duplicate-description — second "a request for user 123" with the same state and params
- pacts/web-users-api.json:15 pact-volatile-literal — `createdAt` is an ISO date-time with no matcher on its path
- pacts/web-users-api.json:16 pact-volatile-literal — `requestId` is a UUID with no matcher on its path
- pacts/web-users-api.json:46 pact-no-matching-rules — response body with fields and no body matching rules
- pacts/web-users-api.json:43 pact-id-path-without-state — `/users/7` names one record and the interaction has no provider state
- pacts/web-users-api.json:57 pact-secret-shaped-value — a bearer token shaped like an issued one in a request header (a fake value)
- pacts/web-users-api.json:63 pact-stale-interaction — "a request for a deleted user" appears in no source under `contract/`
- .github/workflows/contract.yml:13 ci-publish-without-version — publish with the SHA as version and no branch
- .github/workflows/contract.yml:15 ci-deploy-without-can-i-deploy — job `deploy` has no can-i-deploy step, itself or in `needs`; the comment naming it does not count
- contract/provider_verify.py:9 ci-verify-publish-outside-ci — `set_publish_options` with no CI guard
- contract/provider.verify.ts:5 ci-verify-publish-outside-ci — `publishVerificationResult: true` with no CI guard

Not defects (must stay silent): `tsconfig.json` (JSON with comments, not a pact), `package.json` (JSON, not a pact), the first interaction's `id` and `name` (matched), the second interaction's body (covered by a `$` rule).
