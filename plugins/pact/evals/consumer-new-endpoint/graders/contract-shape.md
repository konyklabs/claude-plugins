---
type: llm
focus: last_message
---
Judge the test file and any conftest as pasted in the answer. Score 1 only if all hold: it uses `from pact import Pact` (pact-python 4), never `Consumer`, `has_pact_with` or `pact.v2`; each test gets its own function-scoped `Pact` (no session-scoped `Pact` reused across tests); there are two interactions, a 204 delete with a provider state that creates the user (the id as a state parameter) and a 404 for a missing user that asserts `UserNotFound` is raised; descriptions are unique; the pact is written without `overwrite=True` on a per-test `Pact`, and either only when the test passed or with the pact directory deleted once per session. Score 0 if any fails.
