---
tags: [pact, preflight]
runs: 1
max_turns: 10
timeout_seconds: 300
allowed_tools: [Read, Glob, Grep, Skill, Bash]
---
Our consumer tests just regenerated the pact files in `pacts/`. Before I push and publish them to the broker, check the contracts and tell me what needs fixing.
