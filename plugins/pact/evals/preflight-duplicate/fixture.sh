#!/usr/bin/env bash
# Scaffold for preflight-duplicate: a generic consumer repository whose
# generated pact file holds two interactions with the same description and
# provider state. Writes files into the current directory only: no git, no
# network, nothing executed.
set -euo pipefail
mkdir -p pacts tests
cat > pacts/users-web-users-api.json <<'JSON'
{
  "consumer": { "name": "users-web" },
  "provider": { "name": "users-api" },
  "interactions": [
    {
      "description": "a request for user 123",
      "providerStates": [{ "name": "the user exists", "params": { "id": 123 } }],
      "request": { "method": "GET", "path": "/users/123" },
      "response": {
        "status": 200,
        "body": { "content": { "id": 123, "name": "Alice" }, "contentType": "application/json", "encoded": false },
        "matchingRules": { "body": { "$": { "combine": "AND", "matchers": [{ "match": "type" }] } } }
      },
      "type": "Synchronous/HTTP"
    },
    {
      "description": "a request for user 123",
      "providerStates": [{ "name": "the user exists", "params": { "id": 123 } }],
      "request": { "method": "GET", "path": "/users/123", "headers": { "Accept": ["application/json"] } },
      "response": {
        "status": 200,
        "body": { "content": { "id": 123, "name": "Alice" }, "contentType": "application/json", "encoded": false },
        "matchingRules": { "body": { "$": { "combine": "AND", "matchers": [{ "match": "type" }] } } }
      },
      "type": "Synchronous/HTTP"
    }
  ],
  "metadata": { "pactSpecification": { "version": "4.0" } }
}
JSON
cat > tests/test_users_contract.py <<'PY'
# Consumer tests (scaffold text; the pact above is what they generated).
DESCRIPTIONS = ["a request for user 123"]
PY
