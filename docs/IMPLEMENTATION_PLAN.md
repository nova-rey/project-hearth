# Implementation plan

Scope: M0 and M1 only; pause at M1 gate. Full acceptance criteria are in MASTER_SPEC §17. Current increment adds a small PostgreSQL-backed transaction boundary to the CPU-only prototype; full M1 persistence and scheduling remain incomplete.

1. M0: repository, full review, spec preservation, bounded agent instructions, upstream audit, tested reproducible toolchain, CI, contracts, dependency and integration evidence. Open: pinned/locked build tools, lint, documented migration/DB setup, fuller upstream version/license audit and gate evidence.
2. M1: independently reviewed PostgreSQL migrations and explicit unit of work; deterministic scenario and persisted clock, event/receipt/idempotency, resource constraints, due actions, pause/step, restart and export. Prove a fixed two-day move/work/eat/rest policy without inference. Run fresh migration and real PostgreSQL concurrent/idempotency tests. Prototype below is not the target storage adapter.
3. M2 and later require explicit review/continuation. Do not introduce inference, society, or physical game claims ahead of their gates.

Current demo: one actor, adjacency movement, consumption/rest, in-memory receipt deduplication and manual clock progression. A separate PostgreSQL adapter persists this subset. No scenario file, timed work, needs progression, scheduler or physical adapter. See PROGRESS and TEST_MATRIX for exact evidence.
