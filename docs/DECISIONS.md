# Decisions and assumptions

- D001: Objective state is managed by domain rules; inference and physical adapters cannot claim effects without committed or verified evidence. Design intent; durable authority remains to be implemented.
- D002: Identity and timeline must be bound by trusted infrastructure, never a model-supplied identifier. Agent facade pending M2.
- D003: Game time is independent of wall time and scheduling must persist due jobs. Current clock is in memory and has no scheduler.
- D004: Future models use replaceable typed interfaces. No model adapter is implemented.
- D005: Standard-library in-memory prototype is a temporary learning slice, not a replacement for the specification's PostgreSQL M1 requirement. No persistence or concurrency guarantees follow from it.
- D006: User explicitly requested a public repository; this supersedes the spec's private-by-default proposal. Review the unabridged brief for secrets and unrelated private material before upload.
- D007 (accepted by Nova on Rey’s behalf, 2027-01-01): the first persistence slice uses psycopg 3 and a repository-owned, versioned SQL migration rather than the brief's proposed SQLAlchemy/Alembic. This keeps the transaction and row-lock boundary inspectable; migration upgrade path beyond version 1 is not yet implemented. PostgreSQL remains authoritative for this adapter. Revisit the migration approach if schema or operational complexity creates measurable maintenance burden. Version 1 did not originally record a checksum: the v1-to-v2 upgrade establishes a trust-on-first-upgrade baseline and cannot prove an existing v1 schema was not altered before that upgrade.

- D008: New scenarios use version 2 with explicit work and needs rules. Preserve old version-1 canonical snapshots and hashes. A legacy v1 snapshot with no rules has no work site and no automatic need progression; do not infer supply or execute the two-day work policy for it. The later unmerged v1 form with complete explicit rules remains readable. Missing legacy currency defaults to zero.

- D009: Headless events use the run ID and sequence for stable event IDs. `previous_event_id` records chronological continuity; `caused_by_event_id` links a completed/cancelled work event to an evidenced work start. `causation` identifies the immediate command, clock step, work job or operator action. A missing legacy link remains null; a new transition with a missing predecessor or missing work-start evidence stops and rolls back. This is a single-run headless lineage, not a game-save timeline or a proof of agent privacy.

- D010: `two_day_v1` explicitly invokes version 1 of its command, timed-work and wait capabilities; it must not inherit future constructor defaults. Existing stored v1 plans and receipts remain valid. A semantic change requires a new policy version and an explicit migration/review.

- D011: The initial `CommandExecutor` port covers immediate headless commands only. PostgreSQL and a process-local in-memory implementation share that contract; operator inspection is deliberately outside it. The in-memory adapter copies caller inputs and outputs and is non-durable. Timed work, clock, agent-scoped access and physical receipts require separate contracts before being called replaceable.
