---
tags: [pact, writing]
runs: 1
max_turns: 16
timeout_seconds: 480
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---
We just added `delete_user` to `users/client.py`. The users API team wants a consumer-driven contract for it. Write the Pact consumer test in `tests/contract/test_delete_user.py` (pact-python, pytest), covering the cases our client actually handles, and set up whatever fixture the pact file needs. Paste the final test file in your answer.
