# Test matrix

| ID | Evidence / state |
| --- | --- |
| PORT-001 | PARTIAL: immediate-command behavior compared between the process-local mock and real PostgreSQL in `tests/integration/test_adapter_contract.py`; timed work/clock and live-game contracts remain open. |
| EVT-001 | PARTIAL: run-scoped IDs, ordered predecessor links, command/clock/work causation and legacy v6 backfill tested in `tests/integration/test_events.py`; timeline branching and physical receipts remain unimplemented. |
| CORE-001 | PARTIAL: versioned scenario, deterministic identity, persisted canonical snapshot/hash and v1-to-v2 compatibility tested in `tests/integration/test_scenario_replay.py` and `test_scenario_versions.py`; full multi-agent references remain missing. |
| CORE-002 | PARTIAL: bounded initial food and currency, including negative/boolean/overflow rejection; currency transfers are unimplemented. |
| CORE-003 | PARTIAL: unreachable move rejected; agent privacy not implemented. |
| CORE-004 | PARTIAL: versioned command/work/clock capabilities reject unknown versions and preserve legacy version-1 retries; model-facing registry/agent authorization is not implemented. |
| CORE-005 | PARTIAL: pause blocks advance and survives separate-process restart in `tests/integration/test_two_day.py`; full checkpoint/branch restoration missing. |
| CORE-006, CORE-007 | PARTIAL: finite timed work, once-only completion and cancellation tested against PostgreSQL in `tests/integration/test_work.py`; broader failure and native execution unimplemented. |
| CORE-008 | PARTIAL: real concurrent duplicate command/clock delivery, payload mismatch, receipt reuse and atomic rollback in `tests/integration/test_postgres.py` and `tests/integration/test_clock.py`. No physical command/recovery proof. |
| CORE-009 | PARTIAL: real concurrent distinct stale-revision commands: one succeeds and one rejects; broader action coverage missing. |
| SCH-001 | PARTIAL: fixed two-day execution calls no model; policy cursor and timed work persist, and explicit CLI commands drive due actions. No independent scheduler worker. |
| SCH-002–008, PRIV-001–005, MEM-001–003, ECON-001–008, SKILL-001–002, SOC-001–002, PET-001–003, API-001–003, REC-001–003, REC-005, MODEL-001–003, LOAD-001–002 | NOT IMPLEMENTED / NOT RUN. |
| REC-004 | PARTIAL: `tests/integration/test_policy.py` injects rollback at every fixed-policy boundary and kills a process inside a transaction, then resumes; native reservations and game reconciliation not implemented. |
| LIVE-001–005 | NOT RUN: no authorized game environment or bridge. |

No test proves Skyrim behavior. Property-based, fault-recovery beyond transaction rollback, and further migration and failure-injection cases remain pending; v1-to-v2 upgrade and concurrent migration are tested.
