# Decisions and assumptions

- D001: Objective state is managed by domain rules; inference and physical adapters cannot claim effects without committed or verified evidence. Design intent; durable authority remains to be implemented.
- D002: Identity and timeline must be bound by trusted infrastructure, never a model-supplied identifier. Agent facade pending M2.
- D003: Game time is independent of wall time and scheduling must persist due jobs. Current clock is in memory and has no scheduler.
- D004: Future models use replaceable typed interfaces. No model adapter is implemented.
- D005: Standard-library in-memory prototype is a temporary learning slice, not a replacement for the specification's PostgreSQL M1 requirement. No persistence or concurrency guarantees follow from it.
- D006: User explicitly requested a public repository; this supersedes the spec's private-by-default proposal. Review the unabridged brief for secrets and unrelated private material before upload.
- D007 (provisional, review requested): the first persistence slice uses psycopg 3 and a repository-owned, versioned SQL migration rather than the brief's proposed SQLAlchemy/Alembic. This keeps the transaction and row-lock boundary inspectable; migration upgrade path beyond version 1 is not yet implemented. Confirm or replace before expanding the schema. PostgreSQL remains authoritative for this adapter.
