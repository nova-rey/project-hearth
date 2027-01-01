CREATE TABLE run_scenarios (
    run_id text PRIMARY KEY REFERENCES runs(run_id),
    scenario_id text NOT NULL,
    version integer NOT NULL CHECK (version = 1),
    seed bigint NOT NULL CHECK (seed >= 0),
    canonical_json text NOT NULL,
    sha256 text NOT NULL CHECK (length(sha256) = 64)
);
INSERT INTO schema_migrations(version) VALUES (3);
