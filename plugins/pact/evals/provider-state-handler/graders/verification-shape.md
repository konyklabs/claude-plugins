---
type: llm
focus: last_message
---
Judge `tests/provider/test_provider.py` as pasted in the answer. Score 1 only if all hold: `Verifier` from pact-python 4 (not the removed `pact-verifier` script or `pact.v2`); the app served by uvicorn (or another server) in a daemon thread on a free port, waited for before verifying; the `Verifier` host matches the transport URL's host (`host="127.0.0.1"` with a 127.0.0.1 URL, or `localhost` on both); `state_handler(..., teardown=True)` with handler parameters named from `state`, `action`, `parameters`, setting up "the user exists" from the `id` and `name` parameters and clearing the store on teardown; the pact directory as source; a failure surfaces the verifier's output (for example `v.output(...)`) or the answer says where the detail appears. Score 0 if any fails.
