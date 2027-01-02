ALTER TABLE run_scenarios DROP CONSTRAINT run_scenarios_version_check;
ALTER TABLE run_scenarios ADD CONSTRAINT run_scenarios_version_check CHECK (version IN (1, 2));
INSERT INTO schema_migrations(version) VALUES (6);
