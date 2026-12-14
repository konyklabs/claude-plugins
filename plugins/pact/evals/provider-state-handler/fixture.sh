#!/usr/bin/env bash
# Scaffold for provider-state-handler: a generic FastAPI "users" provider with
# an in-memory store and a V4 pact file whose states carry parameters.
# Writes files into the current directory only: no git, no network, nothing executed.
set -euo pipefail
mkdir -p users tests/provider pacts
cat > pyproject.toml <<'TOML'
[project]
name = "users-api"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = ["fastapi>=0.115", "uvicorn>=0.30", "pact-python>=4,<5", "pytest>=8"]
TOML
: > users/__init__.py
cat > users/app.py <<'PY'
from fastapi import FastAPI, HTTPException

app = FastAPI()
USERS: dict = {}


@app.get("/users/{user_id}")
def get_user(user_id: int):
    if user_id not in USERS:
        raise HTTPException(status_code=404)
    return USERS[user_id]
PY
: > tests/provider/__init__.py
cat > pacts/users-web-users-api.json <<'JSON'
{
  "consumer": { "name": "users-web" },
  "provider": { "name": "users-api" },
  "interactions": [
    {
      "description": "a request for user 123",
      "providerStates": [{ "name": "the user exists", "params": { "id": 123, "name": "Alice" } }],
      "request": { "method": "GET", "path": "/users/123" },
      "response": {
        "status": 200,
        "headers": { "Content-Type": ["application/json"] },
        "body": { "content": { "id": 123, "name": "Alice" }, "contentType": "application/json", "encoded": false },
        "matchingRules": { "body": { "$": { "combine": "AND", "matchers": [{ "match": "type" }] } } }
      },
      "type": "Synchronous/HTTP"
    },
    {
      "description": "a request for a missing user",
      "providerStates": [{ "name": "the user does not exist", "params": { "id": 999 } }],
      "request": { "method": "GET", "path": "/users/999" },
      "response": { "status": 404 },
      "type": "Synchronous/HTTP"
    }
  ],
  "metadata": { "pactSpecification": { "version": "4.0" } }
}
JSON
