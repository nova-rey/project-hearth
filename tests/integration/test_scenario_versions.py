"""Compatibility checks for pre-rule v1 snapshots and v2 scenarios."""
import hashlib
import json
from importlib.resources import files
from pathlib import Path
import tempfile
import unittest
import uuid

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from hearth.policy import DurablePolicy
from hearth.postgres import PostgresStore
from hearth.scenario import load_scenario
from integration.test_postgres import DSN

FIXTURE = Path(__file__).resolve().parents[2] / 'scenarios/single_agent.json'

@unittest.skipUnless(DSN, 'HEARTH_TEST_DSN is required for real PostgreSQL tests')
class ScenarioVersionTests(unittest.TestCase):
    def setUp(self):
        self.schema = 'hearth_versions_' + uuid.uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(self.schema)))
        self.dsn = make_conninfo(DSN, options=f'-c search_path={self.schema}')
        self.store = PostgresStore(self.dsn)

    def tearDown(self):
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(self.schema)))

    def scenario(self, *, version, rules=True):
        data = json.loads(FIXTURE.read_text())
        data['version'] = version
        if not rules:
            data.pop('rules')
            data['agent'].pop('currency')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scenario.json'
            path.write_text(json.dumps(data))
            return load_scenario(path)

    def test_legacy_v1_does_not_gain_rules_or_resources(self):
        self.store.migrate()
        legacy = self.scenario(version=1, rules=False)
        self.assertIsNone(legacy.work_site)
        self.assertIsNone(legacy.world.needs_interval)
        self.assertEqual(legacy.world.agent.currency, 0)
        self.store.create_scenario_run('old', legacy)
        before = self.store.scenario_provenance('old')
        self.store.set_paused('old', False)
        self.assertEqual(self.store.advance_once('old', 'wait', 1, 720)['status'], 'succeeded')
        state = self.store.export_run('old')
        self.assertEqual((state['state']['agent']['hunger'], state['state']['agent']['fatigue']), (1, 0))
        self.assertEqual(state['work_sites'], [])
        self.assertEqual(self.store.scenario_provenance('old'), before)
        with self.assertRaisesRegex(ValueError, 'requires explicit work rules'):
            DurablePolicy(self.store).create('policy', legacy)
        with self.assertRaises(KeyError): self.store.inspect('policy')

    def test_v1_explicit_rules_remain_usable_and_v2_requires_rules(self):
        self.store.migrate()
        old_with_rules = self.scenario(version=1, rules=True)
        DurablePolicy(self.store).create('old-rules', old_with_rules)
        result = DurablePolicy(self.store).run('old-rules')
        self.assertEqual(result['scenario']['version'], 1)
        self.assertEqual(result['policy']['status'], 'completed')
        with self.assertRaisesRegex(ValueError, 'invalid scenario fields'):
            self.scenario(version=2, rules=False)

    def test_upgrade_v5_preserves_legacy_snapshot_and_accepts_v2(self):
        names = ('001_initial.sql', '002_timed_work.sql', '003_scenario_provenance.sql',
                 '004_clock_steps.sql', '005_policy_progress.sql')
        with psycopg.connect(self.dsn) as conn:
            for name in names:
                conn.execute(files('hearth').joinpath('migrations', name).read_text())
            conn.execute('ALTER TABLE schema_migrations ADD COLUMN checksum text')
            for index, name in enumerate(names, 1):
                digest = hashlib.sha256(files('hearth').joinpath('migrations', name).read_bytes()).hexdigest()
                conn.execute('UPDATE schema_migrations SET checksum = %s WHERE version = %s', (digest, index))
            conn.execute('ALTER TABLE schema_migrations ALTER COLUMN checksum SET NOT NULL')
        legacy = self.scenario(version=1, rules=False)
        self.store.create_scenario_run('old', legacy)
        before = self.store.scenario_provenance('old')
        self.store.migrate()
        self.assertEqual(self.store.scenario_provenance('old'), before)
        self.store.create_scenario_run('new', self.scenario(version=2))
        self.assertEqual(self.store.scenario_provenance('new')['version'], 2)
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute('SELECT max(version) FROM schema_migrations').fetchone()[0], 6)
