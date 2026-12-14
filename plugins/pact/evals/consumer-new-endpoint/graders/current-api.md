---
type: regex
target: { source: file, path: tests/contract/test_delete_user.py }
pattern: "\\.serve\\("
---
The client runs inside `pact.serve()`, the pact-python 4 mock server; the
removed `Consumer(...).has_pact_with` API also chained `upon_receiving`, so
only `serve()` tells the two apart.
