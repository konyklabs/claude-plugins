---
type: regex
target: { source: file, path: tests/contract/test_delete_user.py }
pattern: "\\.delete_user\\("
---
The test drives the application's own `UserClient.delete_user`, not a raw
`httpx` call against the mock: a raw call proves the mock, not the client.
