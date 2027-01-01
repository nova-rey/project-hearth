CREATE TABLE clock_steps (
    run_id text NOT NULL REFERENCES runs(run_id),
    step_id text NOT NULL,
    request jsonb NOT NULL,
    receipt jsonb NOT NULL,
    PRIMARY KEY (run_id, step_id)
);
INSERT INTO schema_migrations(version) VALUES (4);
