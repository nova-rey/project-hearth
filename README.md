# Project Hearth

Research foundations for persistent independent agents in a rule-governed world, with Skyrim as a future replaceable embodiment. The current implementation is a small **headless prototype**, not a society, model integration, or Skyrim adapter. See [review](docs/REVIEW.md), [plan](docs/IMPLEMENTATION_PLAN.md), and [progress](docs/PROGRESS.md).

## Development

Requires Python 3.12, `uv` 0.9.26 and PostgreSQL 16 for integration tests. No game, GPU or model weights are needed.

```sh
uv sync --frozen
uv run --frozen python -m unittest discover -s tests -v
uv run --frozen python -m hearth.cli
```

Without `HEARTH_TEST_DSN`, database integration tests explicitly report skipped. To run them, point `HEARTH_TEST_DSN` to a **disposable database** whose user can create and drop test schemas, e.g. `export HEARTH_TEST_DSN='postgresql://hearth:password@localhost/hearth_test'`, then run the test command above. Tests create and remove uniquely named schemas; never use a database containing valued data. CI supplies PostgreSQL and runs the integration suite.

The sample CLI uses in-memory state. `hearth.postgres.PostgresStore` separately persists a run, basic clock, receipts, events and headless actions transactionally; it does not yet implement scenario loading, timed work, a durable scheduler or the full M1 gate. No game effect is claimed. Do not use prototype state for consequential work.
