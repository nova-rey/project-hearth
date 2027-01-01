# Progress

M0/M1 remain in progress; neither milestone gate has passed. The preserved master brief, review, assumptions, roadmap, upstream reconnaissance, and test matrix are present. Public repository: https://github.com/nova-rey/project-hearth.

On branch `feat/m1-postgres-foundation`, the headless prototype now has a PostgreSQL adapter with an initial versioned migration and run-row serialization. State, events and receipts commit in one transaction; duplicate payloads return the same receipt, conflicting ID reuse is rejected, and stale revisions reject without an effect. Pause and clock changes are persisted and recorded. This is a partial M1 slice, not a full simulator. The in-memory demonstration remains separate.

Evidence: PostgreSQL 16.16 (Ubuntu user-space package, private local Unix socket), Python 3.12.3 and locked psycopg 3.3.11. `HEARTH_TEST_DSN='host=/tmp/hearth-pg-socket port=55439 dbname=postgres user=nova' .venv/bin/python -m unittest discover -s tests -v` ran nine tests successfully, including real parallel duplicate/stale deliveries, reload and injected receipt-write failure rollback. Migration was run twice against each disposable schema. `uv lock --check` passed. CI has a PostgreSQL service configured but the new branch has not yet been validated remotely. No actual game or inference test ran.

An hourly local user-systemd timer polls issue bodies, issue comments, pull-request review comments and commit comments; new or changed entries are recorded in `~/.local/share/project-hearth-watch/comments.jsonl`. Its first check after issue support detected issues #1 and #2. It is read-only and does not notify or dispatch Codex; see issue #2. It runs only while the host/user service is available.

Next: review/publish the small persistence PR, then implement remaining M1 scope: versioned scenario, durable timed work and scheduling, needs, multi-day deterministic policy, CLI operations, checkpoint/restart and export. Also complete pinned toolchain/lint, broader audit and real migration upgrade tests. No game runtime, GPU, physical receipt or live test is available. The full two-day acceptance gate is not passed.
