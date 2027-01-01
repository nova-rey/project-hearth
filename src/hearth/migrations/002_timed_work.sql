CREATE TABLE work_sites (
    run_id text NOT NULL REFERENCES runs(run_id),
    location text NOT NULL,
    authorized_actor text NOT NULL,
    available integer NOT NULL CHECK (available BETWEEN 0 AND 1000000),
    PRIMARY KEY (run_id, location)
);
CREATE TABLE work_jobs (
    run_id text NOT NULL REFERENCES runs(run_id),
    job_id text NOT NULL,
    request jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('rejected', 'pending', 'completed', 'cancelled')),
    reason text NOT NULL,
    location text,
    due_minute bigint,
    quantity integer,
    PRIMARY KEY (run_id, job_id),
    FOREIGN KEY (run_id, location) REFERENCES work_sites(run_id, location)
);
CREATE UNIQUE INDEX one_pending_work_per_run ON work_jobs(run_id) WHERE status = 'pending';
INSERT INTO schema_migrations(version) VALUES (2);
