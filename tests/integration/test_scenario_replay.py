"""Scenario-to-database replay across run boundaries."""
import hashlib
import json
import tempfile
from pathlib import Path
import unittest
import uuid

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from hearth.core import Command
from hearth.postgres import PostgresStore
from hearth.scenario import load_scenario
from integration.test_postgres import DSN

FIXTURE = Path(__file__).resolve().parents[2] / 'scenarios/single_agent.json'

@unittest.skipUnless(DSN, 'HEARTH_TEST_DSN is required for real PostgreSQL tests')
class ScenarioReplayTests(unittest.TestCase):
    def setUp(self):
        self.schema = 'hearth_scenario_' + uuid.uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(self.schema)))
        self.dsn = make_conninfo(DSN, options=f'-c search_path={self.schema}')
        self.store = PostgresStore(self.dsn)
        self.store.migrate()

    def tearDown(self):
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(self.schema)))

    def test_create_advance_command_restart_replay_across_runs(self):
        scenario = load_scenario(FIXTURE)
        self.store.create_scenario_run('run-a', scenario)
        self.store.create_scenario_run('run-b', load_scenario(FIXTURE))
        provenance = self.store.scenario_provenance('run-a')
        self.assertEqual(provenance['scenario_id'], 'single_agent_v1')
        self.assertEqual(provenance['version'], 2)
        self.assertEqual(provenance['seed'], 13539)
        self.assertEqual(provenance['sha256'], hashlib.sha256(provenance['canonical_json'].encode()).hexdigest())
        command = None
        for run in ('run-a', 'run-b'):
            self.store.set_paused(run, False)
            self.store.advance(run, 60)
            revision = self.store.inspect(run)['revision']
            command = Command('move', scenario.identity.id, revision, 'move', 'field')
            self.assertEqual(self.store.execute(run, command).status, 'succeeded')
        reopened = PostgresStore(self.dsn)
        self.assertEqual(reopened.inspect('run-a'), reopened.inspect('run-b'))
        def normalize(events):
            return [{k: v for k, v in event.items() if k not in ('run_id', 'event_id', 'previous_event_id', 'caused_by_event_id')} for event in events]
        self.assertEqual(normalize(reopened.history('run-a')), normalize(reopened.history('run-b')))
        self.assertEqual(reopened.execute('run-a', command).status, 'succeeded')
        self.assertEqual(len(reopened.history('run-a')), 3)
        self.assertEqual(reopened.inspect('run-b')['state']['agent']['location'], 'field')
        reopened.set_paused('run-a', True)
        self.assertNotEqual(reopened.inspect('run-a'), reopened.inspect('run-b'))

    def test_reject_mutated_snapshot_and_detect_corruption(self):
        scenario = load_scenario(FIXTURE)
        scenario.world.agent.food += 1
        with self.assertRaises(ValueError): self.store.create_scenario_run('bad', scenario)
        with self.assertRaises(KeyError): self.store.inspect('bad')
        self.store.create_scenario_run('run', load_scenario(FIXTURE))
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE run_scenarios SET canonical_json = '{}' WHERE run_id = 'run'")
        with self.assertRaisesRegex(RuntimeError, 'checksum mismatch'):
            self.store.scenario_provenance('run')

    def test_legacy_scenario_and_snapshot_default_currency_to_zero(self):
        data = json.loads(FIXTURE.read_text())
        del data['agent']['currency']
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'old.json'
            path.write_text(json.dumps(data))
            scenario = load_scenario(path)
        self.store.create_scenario_run('legacy', scenario)
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE runs SET state = jsonb_set(state, '{agent}', (state->'agent') - 'currency') WHERE run_id = 'legacy'")
        self.assertEqual(self.store.execute('legacy', Command('rest', scenario.identity.id, 0, 'rest')).status, 'succeeded')
        self.assertEqual(self.store.inspect('legacy')['state']['agent']['currency'], 0)
