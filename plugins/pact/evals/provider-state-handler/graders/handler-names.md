---
type: regex
target: { source: file, path: tests/provider/test_provider.py }
pattern: "def \\w+\\((?=[^)]*\\baction\\b)(?=[^)]*\\bparameters\\b)[^)]*\\)"
---
A state handler takes parameters named `action` and `parameters` (bound by
name: any other name gets nothing and the state change retries for
minutes). `action` is required because cleanup after each interaction
means `teardown=True`.
