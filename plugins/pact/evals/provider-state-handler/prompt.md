---
tags: [pact, writing]
runs: 1
max_turns: 16
timeout_seconds: 480
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---
Our consumer published its pact into `pacts/`. Write the provider verification for our FastAPI users API in `tests/provider/test_provider.py` with pact-python: it has to set up the provider states the pact asks for and clean them up after each interaction. Paste the final test file in your answer.
