# Project Hearth

Research foundations for persistent independent agents in a rule-governed world, with Skyrim as a future replaceable embodiment. The current implementation is a small **headless prototype**, not a society, model integration, or Skyrim adapter. See [review](docs/REVIEW.md), [plan](docs/IMPLEMENTATION_PLAN.md), and [progress](docs/PROGRESS.md).

## Development

Requires Python 3.12.3, `uv` 0.9.26 and PostgreSQL 16 for integration tests. No game, GPU or model weights are needed.

```sh
uv sync --frozen
uv run --frozen ruff check src tests
uv run --frozen python -m hearth.cli --operation capabilities
uv run --frozen python -m unittest discover -s tests -v
uv run --frozen python -m hearth.cli
```

Without `HEARTH_TEST_DSN`, database integration tests explicitly report skipped. To run them, point `HEARTH_TEST_DSN` to a **disposable database** whose user can create and drop test schemas, e.g. `export HEARTH_TEST_DSN='postgresql://hearth:password@localhost/hearth_test'`, then run the test command above. Tests create and remove uniquely named schemas; never use a database containing valued data. CI supplies PostgreSQL and runs the integration suite.

The sample CLI uses in-memory state. `hearth.postgres.PostgresStore` persists scenarios, clock, receipts, finite timed work and events transactionally. A fixed two-day fixture is available; durable policy scheduling and the full M1 gate remain incomplete. No game effect is claimed. Do not use prototype state for consequential work.

## Operator commands (disposable database)

Set `HEARTH_DSN` to a PostgreSQL connection string for a disposable database. Keep credentials out of shell history and logs. For example, with a separately configured local database:

```sh
uv run --frozen python -m hearth.cli --operation two-day --run experiment-1 --scenario scenarios/single_agent.json > run-export.json
uv run --frozen python -m hearth.cli --operation inspect --run experiment-1
uv run --frozen python -m hearth.cli --operation export --run experiment-1
uv run --frozen python -m hearth.cli --operation init --run experiment-2 --scenario scenarios/single_agent.json
uv run --frozen python -m hearth.cli --operation resume --run experiment-2
uv run --frozen python -m hearth.cli --operation step --run experiment-2 --minutes 60 --step-id first-step --expected-revision 1
uv run --frozen python -m hearth.cli --operation pause --run experiment-2
```

The fixed two-day policy is scripted, not autonomous. It leaves the run paused and exports operator-visible state, ordered events, receipts, work jobs and provenance. Scenario rules define the finite work source and the game-time need interval. The command creates a new run. If interrupted, use `--operation policy-status --run experiment-1` and then `--operation policy-run --run experiment-1` to resume its persisted policy; do not rerun the creation command. Operator `step` requires a stable `--step-id` and the originally observed revision. Repeating the same ID and payload returns the original receipt; a changed payload is rejected. The lower-level legacy unkeyed `advance` method remains and must not be retried after an uncertain outcome. The policy is advanced by an explicit operator command, not an independent background worker. Live-game reconciliation and checkpoint branching remain unimplemented.

A policy may also be initialized without running it using `--operation policy-init --run experiment-3 --scenario scenarios/single_agent.json`. Inspect its cursor with `policy-status`, execute a specific cursor using `policy-step --step-index N`, or continue it with `policy-run`. A duplicate step index returns its recorded result. If an outside operation changes the run revision, the policy blocks and requires operator investigation; there is no automatic override.

CI pins the Python patch release, uv version, selected action commits and PostgreSQL linux/amd64 image digest. Ruff currently enforces syntax-error and Pyflakes rules; broader style, typing and dependency-license coverage are still planned. The build backend and uv bootstrap versions are pinned, but their wheel hashes are not yet locked.

The new fixture uses scenario version 2; old version-1 snapshots without rules load without inventing work supply or automatic needs. The capability catalog lists version-1 movement, consumption, rest, wait (keyed game-clock step) and timed work. Initial currency is a bounded integer and is not yet spendable; no trade or ownership semantics are implemented. Older actor snapshots without currency default to zero. The catalog is headless and does not establish any live Skyrim capability.

Operator exports include run-scoped event IDs, chronological predecessor links, and command/clock/work causation. Work completion and cancellation refer to a recorded work-start event when available; missing evidence stops new work transitions. Legacy backfill does not invent missing history. These links describe the headless run, not a Skyrim save timeline.

`CommandExecutor` is a narrow repository-owned port for immediate headless commands. Its in-memory implementation is a process-local mock, not a durable store or game bridge. Operator inspection is separate from the port; an agent-scoped privacy facade is not yet implemented.
