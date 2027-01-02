"""Idempotent game clock steps against real PostgreSQL."""
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from hearth.core import Agent, World
from hearth.postgres import PostgresStore
from hearth.work import WorkRequest
from integration.test_postgres import DSN

@unittest.skipUnless(DSN, 'HEARTH_TEST_DSN is required for real PostgreSQL tests')
class ClockStepTests(unittest.TestCase):
    def setUp(self):
        self.schema = 'hearth_clock_' + uuid.uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(self.schema)))
        self.dsn = make_conninfo(DSN, options=f'-c search_path={self.schema}')
        self.store = PostgresStore(self.dsn)
        self.store.migrate()
        self.store.create_run('run', World(Agent('a', 'field', 1), {'field': ()}), {'field': ('a', 2)})
        self.store.set_paused('run', False)
        self.store.start_work('run', WorkRequest('work', 'a', 1, 60, 2))

    def tearDown(self):
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(self.schema)))

    def test_concurrent_duplicate_step_completes_work_once(self):
        barrier = threading.Barrier(2)
        def step():
            barrier.wait(timeout=5)
            return self.store.advance_once('run', 'step', 2, 60)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.submit(step), pool.submit(step)
            left, right = a.result(timeout=10), b.result(timeout=10)
        self.assertEqual(left, right)
        self.assertEqual(left['status'], 'succeeded')
        self.assertEqual(left['effects']['after']['minute'], 60)
        self.assertEqual(self.store.inspect('run')['state']['agent']['food'], 3)
        self.assertEqual(self.store.work_receipt('run', 'work').status, 'completed')
        self.assertEqual(sum(e['type'] == 'work_completed' for e in self.store.history('run')), 1)
        with self.assertRaises(ValueError): self.store.advance_once('run', 'step', 2, 61)
        with self.assertRaises(ValueError): self.store.advance_once('run', 'work', 2, 60)

    def test_receipt_failure_rolls_back_time_and_work(self):
        with psycopg.connect(self.dsn) as conn:
            conn.execute("""CREATE FUNCTION reject_clock() RETURNS trigger AS $$
                BEGIN RAISE EXCEPTION 'injected'; END; $$ LANGUAGE plpgsql""")
            conn.execute('CREATE TRIGGER fail_clock BEFORE INSERT ON clock_steps FOR EACH ROW EXECUTE FUNCTION reject_clock()')
        with self.assertRaises(psycopg.Error): self.store.advance_once('run', 'step', 2, 60)
        self.assertEqual(self.store.inspect('run')['state']['minute'], 0)
        self.assertEqual(self.store.inspect('run')['state']['agent']['food'], 1)
        self.assertEqual(self.store.work_receipt('run', 'work').status, 'pending')
        with psycopg.connect(self.dsn) as conn: conn.execute('DROP TRIGGER fail_clock ON clock_steps')
        self.assertEqual(self.store.advance_once('run', 'step', 2, 60)['status'], 'succeeded')

    def test_stale_and_paused_rejections_are_stable(self):
        stale = self.store.advance_once('run', 'stale', 1, 60)
        self.assertEqual(stale['reason'], 'stale revision')
        self.assertEqual(self.store.advance_once('run', 'stale', 1, 60), stale)
        self.store.set_paused('run', True)
        paused = self.store.advance_once('run', 'paused', 3, 60)
        self.assertEqual(paused['reason'], 'clock paused')
        self.assertEqual(self.store.inspect('run')['state']['minute'], 0)

    def test_unknown_version_and_legacy_wait_retry(self):
        unsupported = self.store.advance_once('run', 'bad-version', 2, 60, version=2)
        self.assertEqual(unsupported['reason'], 'unsupported capability version')
        self.assertEqual(self.store.inspect('run')['state']['minute'], 0)
        receipt = self.store.advance_once('run', 'legacy', 2, 60)
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE clock_steps SET request = request - 'version' WHERE run_id = 'run' AND step_id = 'legacy'")
        self.assertEqual(self.store.advance_once('run', 'legacy', 2, 60), receipt)
        self.assertEqual(self.store.inspect('run')['state']['minute'], 60)
