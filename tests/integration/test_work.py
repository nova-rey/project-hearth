"""Real database timed-work tests; each uses an isolated temporary schema."""
import threading
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
import uuid
from importlib.resources import files
from concurrent.futures import ThreadPoolExecutor

import psycopg
from hearth.core import Agent, Command, World
from hearth.postgres import PostgresStore
from hearth.work import WorkRequest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from integration.test_postgres import DSN

@unittest.skipUnless(DSN, 'HEARTH_TEST_DSN is required for real PostgreSQL tests')
class WorkTests(unittest.TestCase):
    def setUp(self):
        self.schema = 'hearth_work_' + uuid.uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(self.schema)))
        self.dsn = make_conninfo(DSN, options=f'-c search_path={self.schema}')
        self.store = PostgresStore(self.dsn)
        self.store.migrate()
        self.store.create_run('work', World(Agent('a', 'field', 1), {'field': ()}),
                              {'field': ('a', 3)})
        self.store.set_paused('work', False)

    def tearDown(self):
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(self.schema)))

    def request(self, job='job', qty=2, revision=1, duration=60):
        return WorkRequest(job, 'a', revision, duration, qty)

    def supply(self):
        with psycopg.connect(self.dsn) as conn:
            return conn.execute("SELECT available FROM work_sites WHERE run_id='work'").fetchone()[0]

    def test_pending_restart_due_time_and_exactly_once(self):
        req = self.request()
        accepted = self.store.start_work('work', req)
        self.assertEqual(accepted.status, 'pending')
        self.assertEqual(accepted.effects, {'site_available': -2, 'reserved_supply': 2})
        self.assertEqual(self.supply(), 1)
        self.assertEqual(self.store.inspect('work')['state']['agent']['food'], 1)
        reopened = PostgresStore(self.dsn)
        reopened.advance('work', 59)
        self.assertEqual(reopened.work_receipt('work', 'job').status, 'pending')
        reopened.advance('work', 2)
        receipt = reopened.work_receipt('work', 'job')
        self.assertEqual(receipt.status, 'completed')
        self.assertEqual(receipt.effects, {'reserved_supply': -2, 'food': 2})
        self.assertEqual(reopened.start_work('work', req), receipt)
        self.assertEqual(reopened.inspect('work')['state']['agent']['food'], 3)
        completions = [e for e in reopened.history('work') if e['type'] == 'work_completed']
        self.assertEqual([(e['minute'], e['quantity']) for e in completions], [(60, 2)])
        reopened.advance('work', 20)
        self.assertEqual(reopened.inspect('work')['state']['agent']['food'], 3)

    def test_cancellation_returns_reserved_supply_once(self):
        self.store.start_work('work', self.request())
        self.assertEqual(self.store.cancel_work('work', 'job').status, 'cancelled')
        self.assertEqual(self.store.cancel_work('work', 'job').status, 'cancelled')
        self.assertEqual(self.supply(), 3)
        self.store.advance('work', 120)
        self.assertEqual(self.store.inspect('work')['state']['agent']['food'], 1)
        self.assertFalse(any(e['type'] == 'work_completed' for e in self.store.history('work')))

    def test_invalid_busy_stale_and_pause(self):
        self.assertEqual(self.store.start_work('work', self.request('invalid', qty=4)).status, 'rejected')
        self.assertEqual(self.supply(), 3)
        self.assertEqual(self.store.start_work('work', self.request()).status, 'pending')
        self.assertEqual(self.store.execute('work', Command('move', 'a', 2, 'rest')).reason, 'actor busy')
        self.assertEqual(self.store.start_work('work', self.request('stale')).reason, 'stale revision')
        self.store.set_paused('work', True)
        with self.assertRaises(ValueError): self.store.advance('work', 100)
        self.assertEqual(self.store.work_receipt('work', 'job').status, 'pending')
        self.assertEqual(self.store.inspect('work')['state']['minute'], 0)

    def test_parallel_duplicate_and_payload_mismatch(self):
        barrier = threading.Barrier(2)
        req = self.request()
        def start():
            barrier.wait(timeout=5)
            return self.store.start_work('work', req)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(start) for _ in range(2)]
            self.assertEqual(futures[0].result(timeout=10), futures[1].result(timeout=10))
        self.assertEqual(self.supply(), 1)
        with self.assertRaises(ValueError): self.store.start_work('work', self.request(qty=1))
        self.store.advance('work', 60)
        self.assertEqual(self.store.inspect('work')['state']['agent']['food'], 3)

    def test_completion_write_failure_rolls_back_time_and_goods(self):
        self.store.start_work('work', self.request())
        with psycopg.connect(self.dsn) as conn:
            conn.execute("""CREATE FUNCTION reject_complete() RETURNS trigger AS $$
                BEGIN IF NEW.status = 'completed' THEN RAISE EXCEPTION 'injected'; END IF;
                RETURN NEW; END; $$ LANGUAGE plpgsql""")
            conn.execute('CREATE TRIGGER fail_complete BEFORE UPDATE ON work_jobs FOR EACH ROW EXECUTE FUNCTION reject_complete()')
        with self.assertRaises(psycopg.Error): self.store.advance('work', 60)
        self.assertEqual(self.store.inspect('work')['state']['minute'], 0)
        self.assertEqual(self.store.inspect('work')['state']['agent']['food'], 1)
        self.assertEqual(self.store.work_receipt('work', 'job').status, 'pending')
        with psycopg.connect(self.dsn) as conn: conn.execute('DROP TRIGGER fail_complete ON work_jobs')
        self.store.advance('work', 60)
        self.assertEqual(self.store.work_receipt('work', 'job').status, 'completed')

    def test_completion_and_cancel_race_conserves_source(self):
        self.store.start_work('work', self.request())
        barrier = threading.Barrier(2)
        def finish():
            barrier.wait(timeout=5)
            self.store.advance('work', 60)
        def cancel():
            barrier.wait(timeout=5)
            return self.store.cancel_work('work', 'job')
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.submit(finish), pool.submit(cancel)
            a.result(timeout=10)
            b.result(timeout=10)
        self.assertIn(self.store.work_receipt('work', 'job').status, ('cancelled', 'completed'))
        self.assertEqual(self.supply() + self.store.inspect('work')['state']['agent']['food'], 4)

    def test_upgrade_from_schema_one_preserves_state(self):
        legacy = 'hearth_old_' + uuid.uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(legacy)))
        dsn = make_conninfo(DSN, options=f'-c search_path={legacy}')
        try:
            with psycopg.connect(dsn) as conn:
                conn.execute(files('hearth').joinpath('migrations/001_initial.sql').read_text())
            store = PostgresStore(dsn)
            store.create_run('old', World(Agent('a', 'home', 4), {'home': ()}))
            store.migrate()
            self.assertEqual(store.inspect('old')['state']['agent']['food'], 4)
            with psycopg.connect(dsn) as conn:
                self.assertEqual(conn.execute('SELECT version FROM schema_migrations ORDER BY version').fetchall(), [(1,), (2,), (3,), (4,), (5,), (6,), (7,)])
        finally:
            with psycopg.connect(DSN, autocommit=True) as conn:
                conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(legacy)))

    def test_migration_detects_altered_history_and_migration_file(self):
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE schema_migrations SET checksum = 'tampered' WHERE version = 1")
        with self.assertRaisesRegex(RuntimeError, 'checksum mismatch'):
            self.store.migrate()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'migrations').mkdir()
            for name in ('001_initial.sql', '002_timed_work.sql', '003_scenario_provenance.sql', '004_clock_steps.sql', '005_policy_progress.sql', '006_scenario_v2.sql', '007_event_provenance.sql'):
                (root / 'migrations' / name).write_bytes(files('hearth').joinpath('migrations', name).read_bytes())
            (root / 'migrations/001_initial.sql').write_text('tampered')
            with patch('hearth.postgres.files', return_value=root):
                with self.assertRaisesRegex(RuntimeError, 'checksum mismatch'):
                    self.store.migrate()

    def test_unknown_migration_version_rejected(self):
        with psycopg.connect(self.dsn) as conn:
            conn.execute("INSERT INTO schema_migrations (version, checksum) VALUES (8, 'unknown')")
        with self.assertRaisesRegex(RuntimeError, 'unsupported schema versions'):
            self.store.migrate()

    def test_concurrent_fresh_migration(self):
        fresh = 'hearth_concurrent_' + uuid.uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(fresh)))
        dsn = make_conninfo(DSN, options=f'-c search_path={fresh}')
        try:
            barrier = threading.Barrier(2)
            def migrate():
                barrier.wait(timeout=5)
                PostgresStore(dsn).migrate()
            with ThreadPoolExecutor(max_workers=2) as pool:
                a, b = pool.submit(migrate), pool.submit(migrate)
                a.result(timeout=10)
                b.result(timeout=10)
            with psycopg.connect(dsn) as conn:
                self.assertEqual(conn.execute('SELECT version FROM schema_migrations ORDER BY version').fetchall(), [(1,), (2,), (3,), (4,), (5,), (6,), (7,)])
        finally:
            with psycopg.connect(DSN, autocommit=True) as conn:
                conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(fresh)))

    def test_legacy_work_retry_and_unknown_version(self):
        unsupported = WorkRequest('unsupported', 'a', 1, 60, 2, version=2)
        self.assertEqual(self.store.start_work('work', unsupported).status, 'rejected')
        self.assertEqual(self.supply(), 3)
        request = self.request()
        receipt = self.store.start_work('work', request)
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE work_jobs SET request = request - 'version' WHERE run_id = 'work' AND job_id = 'job'")
        self.assertEqual(self.store.start_work('work', request), receipt)
        self.assertEqual(self.supply(), 1)

    def test_missing_work_start_evidence_stops_completion(self):
        self.store.start_work('work', self.request())
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE events SET event = jsonb_set(event, '{job_id}', to_jsonb('other'::text)) WHERE run_id = 'work' AND event->>'type' = 'work_started'")
        before = self.store.inspect('work')
        with self.assertRaisesRegex(RuntimeError, 'missing work start event'):
            self.store.advance_once('work', 'step', before['revision'], 60)
        self.assertEqual(self.store.inspect('work'), before)
        self.assertEqual(self.store.work_receipt('work', 'job').status, 'pending')
