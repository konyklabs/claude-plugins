#!/usr/bin/env bash
# Scaffold for consumer-new-endpoint: a generic consumer of a "users" API with
# a client over an injected httpx Client, one existing method and one new one with no contract test.
# Writes files into the current directory only: no git, no network, nothing executed.
set -euo pipefail
mkdir -p users tests/contract
cat > pyproject.toml <<'TOML'
[project]
name = "users-web"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = ["httpx>=0.28", "pact-python>=4,<5", "pytest>=8"]
TOML
: > users/__init__.py
cat > users/client.py <<'PY'
from dataclasses import dataclass


class UserNotFound(Exception):
    pass


@dataclass
class User:
    id: int
    name: str


class UserClient:
    """The users API client. `http` is an httpx Client the application builds
    with `base_url` set to the users API (tests build one on the mock's URL)."""

    def __init__(self, http):
        self._http = http

    def get_user(self, user_id: int) -> User:
        r = self._http.get(f"/users/{user_id}", headers={"Accept": "application/json"})
        r.raise_for_status()
        body = r.json()
        return User(id=body["id"], name=body["name"])

    def delete_user(self, user_id: int) -> None:
        """DELETE /users/{id}: 204 on success; 404 raises UserNotFound."""
        r = self._http.delete(f"/users/{user_id}")
        if r.status_code == 404:
            raise UserNotFound(user_id)
        r.raise_for_status()
PY
: > tests/contract/__init__.py
