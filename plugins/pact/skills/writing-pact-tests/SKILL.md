---
name: writing-pact-tests
description: Pact contract tests, consumer-driven, written or reviewed in Python (pact-python 4, pytest) or TypeScript (pact-js, Vitest) - the current API rather than the removed one, provider verification against a listening server, state handlers, and the traps that keep a run green while the contract is wrong. Use for "pact", "contract test", "consumer-driven", "provider verification", "pact file".
when_to_use: Writing a consumer Pact test for a new endpoint, verifying a provider with state handlers, reviewing Pact tests, a pact file with missing or stale interactions, a verifier that hangs or fails with no detail.
---

# Writing Pact tests

A contract test pins what one consumer needs from one provider: the
requests it sends and the parts of each response it reads. It is not a
functional test of the provider. Before adding an interaction, ask the
docs' question: if this scenario were left out, what bug would be missed?
If the answer is "none", leave it out. Business rules, validation edge
cases and error catalogues belong in the provider's own tests.

Use Pact when you own (or can talk to) both sides and the consumer is
code with its own client. Do not use it to drive a UI, to test the whole
consumer stack, or where a schema check against the provider's OpenAPI
document would do (that is bi-directional testing, a PactFlow feature; see
`sharing-pacts`).

## Docs first

A model writing pact-python from memory tends to produce the API that 4.x removed. Before writing
code, read the library's own docs at the installed version: Context7 when
present, otherwise the repository's `docs/` and `MIGRATION.md` at the tag
(`pact-foundation/pact-python`, `pact-foundation/pact-js`). The docs.pact.io
Python page and its specification matrix still describe the removed Ruby
client (spec v2 only); ignore both. pact-python 4 writes spec V4 by default.

## Consumer workflow

1. Write or reuse the real client (the class the application calls). The
   test exercises it; never a raw `httpx`/`fetch` call against the mock.
2. One function-scoped `Pact` per test. Define the interaction: provider
   state with parameters, request, response with matchers on the fields the
   consumer reads.
3. Run the client inside `serve()` (Python) or `executeTest` (TS) and
   assert on what the client returns. Unused interactions fail at exit.
4. Write the pact only when the test passed; delete the pact directory
   once per session before any test writes (Python shape in
   `references/python.md`, TS in `references/typescript.md`).
5. Run `preflighting-pacts` on the result, then share the files
   (`sharing-pacts`).

## Provider workflow

1. Start the real app on a listening port in a thread (uvicorn for an ASGI
   app). Pact does not mount an app in-process.
2. `Verifier(name, host=...)` with the same host as the transport URL, a
   source (directory, file or broker), and a state handler whose
   parameters are named `state`, `action`, `parameters`.
3. Add auth with a custom header, not by loosening the app.
4. `verify()`; on failure, surface `output()` (the exception carries no detail).
5. Publish results only from CI (`sharing-pacts`).

## Traps

| trap | how it fails | do instead |
|---|---|---|
| Removed pact-python API: `Consumer(...).has_pact_with(...)`, `pact.v2`, the `pact-verifier` script | import errors on 4.x, or a pin to `<4` to keep the removed pieces | `Pact("consumer", "provider")`, `from pact import match`, `Verifier` |
| `write_file()` merges into an existing file | a renamed interaction leaves the old one in the pact; the provider must keep honouring it | delete the pact directory once per session, then merge |
| `write_file(..., overwrite=True)` with a per-test `Pact` | each test replaces the file: only the last test's interaction survives, and the run is green | default merge plus the session delete |
| The session delete under pytest-xdist | each worker runs session fixtures; a late worker can delete a fast one's file (racy in principle, not observed) | delete in `pytest_sessionstart` only when `workerinput` is absent (controller), in the top-level conftest |
| The docs' fixture (`yield pact; pact.write_file(...)`) | writes the interaction even when the test failed | write only when the call phase passed (`references/python.md`) |
| One session-scoped `Pact` reused across tests | the second `serve()` fails: `RuntimeError: The interaction state could not be updated.` | a fresh `Pact` per test |
| The provider app mounted in-process (a test client, an ASGI transport) | the verifier replays over HTTP to a URL; it has no hook for an app object | the real server in a daemon thread on a free port |
| `Verifier(name)` with a `127.0.0.1` transport | `ValueError: Host mismatch: 127.0.0.1 != localhost` before any request | `Verifier(name, host="127.0.0.1")`, or serve on `localhost` |
| State handler parameters bound by name, not position | `(state, params)` gets nothing for `params`: HTTP 500 from the state callback, retried with backoff, the test looks hung and fails after minutes (382 s for three interactions) | name them exactly `state`, `action`, `parameters` |
| `teardown=True` with a handler that has no `action` | the setup body runs again as teardown, no error | always take `action` when `teardown=True` |
| `verify()` failure | a bare `RuntimeError: Failed to execute verifier for VerifierHandle(...)`; a missing transport raises the same type | catch, re-raise with `v.output(strip_ansi=True)`; pytest also shows it under captured stdout |
| `set_error_on_empty_pact()` with local sources | no effect: an empty directory, an empty pact or no source at all verifies green; so does a `filter` that matches nothing | assert the pact directory holds at least one interaction before `verify()` |
| A raw HTTP call against the mock | the pact passes and proves nothing about the client | call the real client |
| Exact values on fields the consumer does not use | the provider cannot change them without breaking the build | type matchers (`match.like`, `match.int`, `match.str`), regex only where format matters |
| Random data (UUIDs, `now()`) as example values | the pact changes every run; the broker sees a new contract each build | fixed example values behind matchers |
| Duplicate interaction descriptions | the broker de-duplicates on description plus state: one is dropped silently | unique descriptions (the preflight blocks on it) |
| pact-js: `executeTest` not awaited or returned | green with exit 0 when nothing keeps the worker alive; no pact file written | `await` it; lint with `@typescript-eslint/no-floating-promises` |
| jsdom or happy-dom as proof of browser CORS | jsdom uses Node's `fetch` (no CORS at all); happy-dom preflights even simple requests | leave the mock's `cors` at its default; test CORS in a real browser |

## Choosing what goes in the pact

- Request: method, path, the query and headers the provider must see
  (content type, accept, auth scheme). Not tracing headers.
- Response: the status and only the fields the consumer reads, with
  matchers. A field the client ignores is not part of the contract.
- One interaction per behaviour the consumer depends on: found, not
  found, created, the one error it handles distinctly.
- Provider states describe data, not steps: "the user 123 exists", with
  the id as a state parameter so the provider can create it.

## References

- `references/python.md`: consumer fixture, provider verification with
  uvicorn in a thread, the three state-handler forms, auth, messages,
  async clients.
- `references/typescript.md`: the V4 `Pact` under Vitest with a real
  fetch client, the await rule, the pact directory, test environments.
- `references/review-lens.md`: the ordered checklist for reviewing Pact
  tests, each item with the failure scenario a finding carries.

## Sources

https://github.com/pact-foundation/pact-python/blob/main/MIGRATION.md,
https://github.com/pact-foundation/pact-python/blob/main/docs/consumer.md,
https://github.com/pact-foundation/pact-python/blob/main/docs/provider.md,
https://github.com/pact-foundation/pact-js/blob/master/docs/consumer.md,
https://docs.pact.io/consumer/contract_tests_not_functional_tests.md,
https://docs.pact.io/consumer.md,
https://docs.pact.io/getting_started/versioning_in_the_pact_broker.md,
and the stale https://docs.pact.io/implementation_guides/python.md and
https://docs.pact.io/getting_started/specification.md; fetched 2026-12-14.
Trap rows run on 2026-12-14 with pact-python 4.2.0 /
@pact-foundation/pact 17.1.4: merge, overwrite, failed-test write,
session `Pact`, host mismatch, state-handler names and teardown, bare
`RuntimeError`, empty pact, unawaited `executeTest`, jsdom and happy-dom.
From docs and source reading, not run: the removed API (and the Ruby
client behind `<4`, inference), the in-process mount, raw HTTP calls,
exact values, random data, duplicate descriptions; the xdist delete race
is racy in principle and was not observed in 25 runs.
