CREATE TABLE policy_runs (
    run_id text PRIMARY KEY REFERENCES runs(run_id),
    policy_version text NOT NULL,
    scenario_sha256 text NOT NULL,
    plan jsonb NOT NULL,
    next_index integer NOT NULL CHECK (next_index >= 0),
    expected_revision bigint NOT NULL CHECK (expected_revision >= 0),
    status text NOT NULL CHECK (status IN ('ready', 'blocked', 'completed')),
    reason text NOT NULL
);
CREATE TABLE policy_step_receipts (
    run_id text NOT NULL REFERENCES policy_runs(run_id),
    step_index integer NOT NULL CHECK (step_index >= 0),
    result jsonb NOT NULL,
    PRIMARY KEY (run_id, step_index)
);
INSERT INTO schema_migrations(version) VALUES (5);
