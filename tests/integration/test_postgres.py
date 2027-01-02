"""Run against a disposable PostgreSQL database via HEARTH_TEST_DSN."""
import os
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from hearth.core import Agent, Command, World
from hearth.postgres import PostgresStore

DSN = os.environ.get('HEARTH_TEST_DSN')

@unittest.skipUnless(DSN, 'HEARTH_TEST_DSN is required for real PostgreSQL tests')
class PostgresTests(unittest.TestCase):
    def setUp(self):
        self.schema = 'hearth_test_' + uuid.uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(self.schema)))
        self.dsn = make_conninfo(DSN, options=f'-c search_path={self.schema}')
        self.store = PostgresStore(self.dsn)
        self.store.migrate()
        self.store.migrate()
        self.store.create_run('run', World(Agent('a', 'home', 1, hunger=1),
                              {'home': ('field',), 'field': ('home',)}))

    def tearDown(self):
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(self.schema)))

    def test_restart_replay_and_pause(self):
        command = Command('c', 'a', 0, 'consume')
        self.assertEqual(self.store.execute('run', command).status, 'succeeded')
        reopened = PostgresStore(self.dsn)
        self.assertEqual(reopened.execute('run', command).status, 'succeeded')
        self.assertEqual(reopened.inspect('run')['state']['agent']['food'], 0)
        self.assertEqual(len(reopened.history('run')), 1)
        with self.assertRaises(ValueError): reopened.advance('run', 1)
        reopened.set_paused('run', False)
        reopened.advance('run', 60)
        reopened.set_paused('run', True)
        self.assertEqual(PostgresStore(self.dsn).inspect('run')['state']['minute'], 60)

    def test_parallel_duplicate_delivery_and_conflicting_payload(self):
        barrier = threading.Barrier(2)
        command = Command('same', 'a', 0, 'consume')
        def run():
            barrier.wait(timeout=5)
            return self.store.execute('run', command)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run) for _ in range(2)]
            results = [f.result(timeout=10) for f in futures]
        self.assertEqual(results[0], results[1])
        self.assertEqual(len(self.store.history('run')), 1)
        self.assertEqual(self.store.inspect('run')['state']['agent']['food'], 0)
        with self.assertRaises(ValueError):
            self.store.execute('run', Command('same', 'a', 0, 'rest'))
        with self.assertRaises(ValueError):
            self.store.execute('run', Command('same', 'a', False, 'consume'))

    def test_parallel_distinct_commands_only_one_old_revision_commits(self):
        barrier = threading.Barrier(2)
        def run(command):
            barrier.wait(timeout=5)
            return self.store.execute('run', command)
        commands = [Command('one', 'a', 0, 'consume'), Command('two', 'a', 0, 'consume')]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, commands))
        self.assertEqual(sorted(r.status for r in results), ['rejected', 'succeeded'])
        self.assertEqual(len(self.store.history('run')), 1)
        self.assertEqual(self.store.inspect('run')['state']['agent']['food'], 0)

    def test_receipt_write_failure_rolls_back_effect_and_event(self):
        with psycopg.connect(self.dsn) as conn:
            conn.execute("""CREATE FUNCTION reject_receipt() RETURNS trigger AS $$
                BEGIN RAISE EXCEPTION 'injected failure'; END; $$ LANGUAGE plpgsql""")
            conn.execute('CREATE TRIGGER fail_receipt BEFORE INSERT ON receipts FOR EACH ROW EXECUTE FUNCTION reject_receipt()')
        with self.assertRaises(psycopg.Error):
            self.store.execute('run', Command('c', 'a', 0, 'consume'))
        self.assertEqual(self.store.inspect('run')['state']['agent']['food'], 1)
        self.assertEqual(self.store.inspect('run')['revision'], 0)
        self.assertEqual(self.store.history('run'), [])
        with psycopg.connect(self.dsn) as conn:
            conn.execute('DROP TRIGGER fail_receipt ON receipts')
        self.assertEqual(self.store.execute('run', Command('c', 'a', 0, 'consume')).status, 'succeeded')

    def test_legacy_command_retry_defaults_to_version_one(self):
        command = Command('legacy', 'a', 0, 'consume')
        original = self.store.execute('run', command)
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE receipts SET command = command - 'version' WHERE run_id = 'run' AND command_id = 'legacy'")
        self.assertEqual(self.store.execute('run', command), original)
        self.assertEqual(self.store.inspect('run')['state']['agent']['food'], 0)
