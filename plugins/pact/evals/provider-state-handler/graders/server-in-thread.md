---
type: regex
target: { source: file, path: tests/provider/test_provider.py }
pattern: "Thread\\("
---
The provider runs as a listening server in a thread: the verifier replays
over HTTP and has no hook for an app object or a test client.
