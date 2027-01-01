# Test matrix

| ID | Evidence / state |
| --- | --- |
| CORE-001 | PARTIAL: `tests/test_core.py::test_invalid_scenario` validates two malformed initial values; versioned scenario/seed and normalized snapshots not implemented. |
| CORE-002 | PARTIAL: negative initial food rejected; currency and overflow mutations unimplemented. |
| CORE-003 | PARTIAL: unknown/nonadjacent move rejected in `test_invalid_and_stale_do_not_mutate`; agent privacy not implemented. |
| CORE-004 | PARTIAL: unsupported capability rejected by code; capability versions unimplemented. |
| CORE-005 | PARTIAL: pause prevents advance in `test_paused_time`; restart persistence unimplemented. |
| CORE-006, CORE-007 | NOT IMPLEMENTED: timed work and interruptions. |
| CORE-008 | PARTIAL: `test_valid_move_and_duplicate` checks same-process dedupe and payload conflict; durable/concurrent idempotency unproven. |
| CORE-009 | PARTIAL: stale revision rejected in `test_invalid_and_stale_do_not_mutate`; transaction concurrency untested. |
| SCH-001 | PARTIAL: no inference implementation exists; actual durable scheduling unimplemented. |
| SCH-002–008, PRIV-001–005, MEM-001–003, ECON-001–008, SKILL-001–002, SOC-001–002, PET-001–003, API-001–003, REC-001–005, MODEL-001–003, LOAD-001–002 | NOT IMPLEMENTED / NOT RUN. |
| LIVE-001–005 | NOT RUN: no authorized game environment or bridge. |

No test is evidence of actual Skyrim behavior. PostgreSQL, migrations, property-based and real-concurrency tests are pending.
