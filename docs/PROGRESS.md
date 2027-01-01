# Progress

2027-01-01: M0/M1 in progress, neither gate passed. Full brief preserved unchanged locally; review, assumptions, roadmap, upstream reconnaissance and test matrix written. Created a small standard-library in-memory prototype with manual clock, adjacency movement, finite food, rest and duplicate receipt handling. This is not PostgreSQL, a durable scheduler, a completed M1, an LLM, or a game adapter.

Verification command: `PYTHONPATH=src python3 -m unittest discover -s tests -v` and `PYTHONPATH=src python3 -m hearth.cli`. Both passed locally: five tests and the demo on Python 3.12.3. CI configuration exists but has not run remotely.

Blockers: GitHub CLI authentication check hangs; connector identifies nova-rey but exposes no repository-creation tool. Browser host unavailable. Game runtime, GPU and live tests unavailable. A durable GitHub comment watcher has not been created or verified.

Next: establish authorized remote and mailbox; lock toolchain; implement PostgreSQL migrations and first transactional persisted vertical slice with true crash and concurrency tests. Complete M0 and M1 gate, then await review.
