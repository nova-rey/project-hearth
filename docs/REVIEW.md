# Specification review

Reviewed against the full commissioning brief, 2027-01-01. The document is a sound research charter: it separates intention from evidence, private belief from objective state, and simulation from physical execution; it sets measurable gates and avoids presupposing an emergent story. Its staged approach should be retained.

## Findings and decisions needed before dependent milestones

1. **Critical — save/load and physical effects.** An acknowledgement is not an observed final state; disconnects and loading an old save can make outcomes unknowable. The bridge must stop and reconcile rather than retry a possibly applied transfer. Define checkpoint identity, epoch persistence and an explicit operator branch/reconcile procedure before M5. This is a design requirement, not a proven implementation.
2. **Critical — privacy boundary.** Shared inference and an operator's omniscient views can leak private state unless agent identity and timeline are bound by trusted context at every retrieval. Threat-model event delivery, logs, traces, and caches as well as query APIs; cross-agent and cross-timeline tests are M2/M3 gates.
3. **High — exactly-once is a transactional property, not just an ID.** Bind a command ID to its complete immutable payload, reject mismatched reuse, and commit state, event and receipt together. PostgreSQL concurrency tests must cover simultaneous delivery and contention. No current prototype result proves that property across processes or crashes.
4. **High — time and work semantics need precision.** Define ordering at equal game times, pause versus operator step, whether work reserves inputs, interruption/partial-effect rules, and how clock jumps process due jobs. M1 must test restart and simultaneous due events, not only normal progress.
5. **High — external APIs and licenses are moving targets.** Candidate documentation does not demonstrate actor-specific remote commands with verified completion or rights to redistribute implementation. Pin exact releases and test the complete actor/action/receipt path on a disposable profile. See UPSTREAM_AUDIT.md.
6. **High — public GitHub mailbox is an untrusted input.** A comment's presence is not authority. Restrict task directives to authenticated, explicitly authorized identities and review requested actions against current user instructions. Never execute code or grant permissions based on NPC data, comments by unknown users or quoted logs. A watcher must not imply automatic execution or verified end-to-end dispatch.
7. **Medium — research validity.** Deterministic fixtures test mechanics, not emergence. Predefine scenarios, measures, seeds, and negative-result reporting; compare same conditions across policies and distinguish operator interventions and model output from committed effects.
8. **Medium — M1 is still a sizable milestone.** Split into reviewable increments, but don't call M1 complete until its PostgreSQL migration, two-day policy, timed work, durable resume, and gate tests pass. Avoid premature scaffolding for M2+.
9. **Medium — reproducibility.** Lock and audit dependencies, pin toolchain and CI actions, and capture exact commands, version and output. Current standard-library prototype is dependency-free at runtime; its build backend is not locked and CI actions are tag-pinned, so M0 gate is open.
10. **Medium — resource and range definitions.** Establish checked integer bounds for all values and changes, initial scenario schema and identifiers, and explicit sources/sinks. Reject booleans and floats where integers are required. In-memory prototype only covers a narrow subset.

## Ambiguities

Public repository visibility explicitly chosen by Rey overrides the spec's initial private-repository recommendation. The preserved brief includes the project owner’s stated infrastructure context; review the publication contents for secrets and unrelated private material. Exact owner is the authenticated account `nova-rey`; verify before creating a repository. Scheduling cadence is unspecified; hourly is a reasonable starting point for monitoring, subject to available scheduling environment. Decide trusted comment authors and instruction escalation before executing any comment. Skyrim runtime, GPU, final settlement, voice and occupancy are not M0/M1 blockers.

## Priority order

Establish reviewable repository and reproducible toolchain; replace or isolate the disposable in-memory prototype with PostgreSQL-backed transactional vertical slice; introduce persisted clock, scenario, command/receipt/event and migration; then implement due actions, work, needs, checkpoint/restart and two-day acceptance with real-database fault and concurrency tests. Do not move to M2 before review of M1 gate.
