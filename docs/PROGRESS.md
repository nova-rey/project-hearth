# Progress

2027-01-01: M0/M1 in progress, neither gate passed. Full brief preserved unchanged locally; review, assumptions, roadmap, upstream reconnaissance and test matrix written. Created a small standard-library in-memory prototype with manual clock, adjacency movement, finite food, rest and duplicate receipt handling. This is not PostgreSQL, a durable scheduler, a completed M1, an LLM, or a game adapter.

Verification command: `PYTHONPATH=src python3 -m unittest discover -s tests -v` and `PYTHONPATH=src python3 -m hearth.cli`. Both passed locally: five tests and the demo on Python 3.12.3. CI configuration exists but has not run remotely.

Update 2027-01-01: public repository created at https://github.com/nova-rey/project-hearth. The initial CPU smoke workflow passed. An hourly user-systemd timer on the local host polls issue, pull-request review and commit comments and records new or updated comments under ~/.local/share/project-hearth-watch/. Its first scheduled-service invocation succeeded. It is read-only: it does not notify, dispatch Codex, or execute instructions, and runs only while the host and user service are available. Comment authorship must be verified before taking instructions.

Blockers: automatic comment-to-Codex dispatch is not established; game runtime, GPU and live tests unavailable.

Next: establish authorized remote and mailbox; lock toolchain; implement PostgreSQL migrations and first transactional persisted vertical slice with true crash and concurrency tests. Complete M0 and M1 gate, then await review.

Scenario-loader branch: `feat/m1-scenario-loader` adds a strict version-1 single-agent JSON fixture, stable deterministic actor identity, reference validation and a CLI demonstration. Eight standard-library tests passed locally; this remains in-memory and is not the complete scenario or M1 gate. See `docs/SCENARIOS.md`.
