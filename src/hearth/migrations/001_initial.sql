-- Every run is serialized by locking its row. Effects, events, and receipts
-- are committed together in the transaction that owns this row.
CREATE TABLE schema_migrations (version integer PRIMARY KEY);
CREATE TABLE runs (
    run_id text PRIMARY KEY,
    state jsonb NOT NULL,
    revision bigint NOT NULL CHECK (revision >= 0)
);
CREATE TABLE receipts (
    run_id text NOT NULL REFERENCES runs(run_id),
    command_id text NOT NULL,
    command jsonb NOT NULL,
    receipt jsonb NOT NULL,
    PRIMARY KEY (run_id, command_id)
);
CREATE TABLE events (
    run_id text NOT NULL REFERENCES runs(run_id),
    sequence bigint NOT NULL CHECK (sequence > 0),
    event jsonb NOT NULL,
    PRIMARY KEY (run_id, sequence)
);
INSERT INTO schema_migrations(version) VALUES (1);
