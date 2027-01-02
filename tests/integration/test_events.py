"""Run-scoped event IDs, predecessor links and evidence-backed causation."""
import hashlib
from importlib.resources import files
from pathlib import Path
import unittest
import uuid

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb
from hearth.policy import DurablePolicy
from hearth.postgres import PostgresStore
from hearth.scenario import load_scenario
from integration.test_postgres import DSN

FIXTURE = Path(__file__).resolve().parents[2] / 'scenarios/single_agent.json'

@unittest.skipUnless(DSN, 'HEARTH_TEST_DSN is required for real PostgreSQL tests')
class EventTests(unittest.TestCase):
    def setUp(self):
        self.schema = 'hearth_events_' + uuid.uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(self.schema)))
        self.dsn = make_conninfo(DSN, options=f'-c search_path={self.schema}')
        self.store = PostgresStore(self.dsn)

    def tearDown(self):
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(self.schema)))

    def test_event_identity_chain_and_work_causation_across_runs(self):
        self.store.migrate()
        policy = DurablePolicy(self.store)
        all_ids = set()
        for run in ('alpha', 'beta'):
            policy.create(run, load_scenario(FIXTURE))
            events = policy.run(run)['events']
            for index, event in enumerate(events, 1):
                self.assertEqual(event['run_id'], run)
                self.assertEqual(event['sequence'], index)
                self.assertEqual(event['event_id'], f'{run}#{index}')
                self.assertEqual(event['previous_event_id'], f'{run}#{index-1}' if index > 1 else None)
                self.assertNotIn(event['event_id'], all_ids)
                all_ids.add(event['event_id'])
            starts = {event['job_id']: event['event_id'] for event in events if event['type'] == 'work_started'}
            completed = [event for event in events if event['type'] == 'work_completed']
            self.assertEqual(len(completed), 2)
            for event in completed:
                self.assertEqual(event['caused_by_event_id'], starts[event['job_id']])
                self.assertEqual(event['causation']['type'], 'clock_step')
                self.assertEqual(event['correlation_id'], event['job_id'])
            self.assertTrue(any(event['causation']['type'] == 'command' for event in events))
            self.assertTrue(any(event['causation']['type'] == 'operator' for event in events))

    def test_v6_backfill_preserves_payload_and_does_not_invent_missing_links(self):
        names = ('001_initial.sql', '002_timed_work.sql', '003_scenario_provenance.sql',
                 '004_clock_steps.sql', '005_policy_progress.sql', '006_scenario_v2.sql')
        with psycopg.connect(self.dsn) as conn:
            for name in names:
                conn.execute(files('hearth').joinpath('migrations', name).read_text())
            conn.execute('ALTER TABLE schema_migrations ADD COLUMN checksum text')
            for index, name in enumerate(names, 1):
                digest = hashlib.sha256(files('hearth').joinpath('migrations', name).read_bytes()).hexdigest()
                conn.execute('UPDATE schema_migrations SET checksum = %s WHERE version = %s', (digest, index))
            conn.execute('ALTER TABLE schema_migrations ALTER COLUMN checksum SET NOT NULL')
        self.store.create_scenario_run('old', load_scenario(FIXTURE))
        original = [
            (1, {'type': 'work_started', 'job_id': 'job', 'minute': 3, 'revision': 1, 'quantity': 2}),
            (2, {'type': 'work_completed', 'job_id': 'job', 'clock_step_id': 'clock', 'minute': 63, 'revision': 2, 'quantity': 2}),
            (4, {'type': 'work_cancelled', 'job_id': 'missing', 'minute': 64, 'revision': 4}),
        ]
        with psycopg.connect(self.dsn) as conn:
            for sequence, event in original:
                conn.execute('INSERT INTO events VALUES (%s,%s,%s)', ('old', sequence, Jsonb(event)))
        self.store.migrate()
        migrated = self.store.history('old')
        for (_, before), after in zip(original, migrated):
            for key, value in before.items(): self.assertEqual(after[key], value)
        self.assertEqual(migrated[1]['previous_event_id'], 'old#1')
        self.assertEqual(migrated[1]['caused_by_event_id'], 'old#1')
        self.assertEqual(migrated[1]['causation'], {'type': 'clock_step', 'id': 'clock'})
        self.assertIsNone(migrated[2]['previous_event_id'])
        self.assertIsNone(migrated[2]['caused_by_event_id'])
        self.store.migrate()
        self.assertEqual(self.store.history('old'), migrated)

    def test_missing_predecessor_stops_new_transition(self):
        self.store.migrate()
        self.store.create_scenario_run('run', load_scenario(FIXTURE))
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE runs SET revision = 1 WHERE run_id = 'run'")
        before = self.store.inspect('run')
        with self.assertRaisesRegex(RuntimeError, 'missing previous event'):
            self.store.set_paused('run', False)
        self.assertEqual(self.store.inspect('run'), before)
