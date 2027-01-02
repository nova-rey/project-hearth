"""Exercise durable policy boundaries against real PostgreSQL."""
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from hearth.policy import DurablePolicy
from hearth.core import Command
from hearth.work import WorkRequest
from hearth.postgres import PostgresStore
from hearth.scenario import load_scenario
from integration.test_postgres import DSN

FIXTURE = Path(__file__).resolve().parents[2] / 'scenarios/single_agent.json'

@unittest.skipUnless(DSN, 'HEARTH_TEST_DSN is required for real PostgreSQL tests')
class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.schema = 'hearth_policy_' + uuid.uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(self.schema)))
        self.dsn = make_conninfo(DSN, options=f'-c search_path={self.schema}')
        self.store = PostgresStore(self.dsn)
        self.store.migrate()
        self.policy = DurablePolicy(self.store)
        self.policy.create('run', load_scenario(FIXTURE))

    def tearDown(self):
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(self.schema)))

    def test_rollback_at_every_boundary_and_resume_equals_baseline(self):
        self.policy.create('baseline', load_scenario(FIXTURE))
        baseline = self.policy.run('baseline')
        while self.policy.status('run')['status'] == 'ready':
            index = self.policy.status('run')['next_index']
            before = self.store.export_run('run')
            with psycopg.connect(self.dsn) as conn:
                conn.execute("""CREATE FUNCTION reject_policy() RETURNS trigger AS $$
                    BEGIN RAISE EXCEPTION 'injected'; END; $$ LANGUAGE plpgsql""")
                conn.execute('CREATE TRIGGER fail_policy BEFORE INSERT ON policy_step_receipts FOR EACH ROW EXECUTE FUNCTION reject_policy()')
            with self.assertRaises(psycopg.Error): self.policy.step('run', index)
            self.assertEqual(self.store.export_run('run'), before)
            with psycopg.connect(self.dsn) as conn:
                conn.execute('DROP TRIGGER fail_policy ON policy_step_receipts')
                conn.execute('DROP FUNCTION reject_policy()')
            first = self.policy.step('run', index)
            self.assertEqual(self.policy.step('run', index), first)
        actual = self.store.export_run('run')
        actual.pop('run_id'); baseline.pop('run_id')
        def normalized(result):
            value = dict(result)
            value['events'] = [{k: v for k, v in event.items() if k not in ('run_id', 'event_id', 'previous_event_id', 'caused_by_event_id')} for event in result['events']]
            return value
        self.assertEqual(normalized(actual), normalized(baseline))
        self.assertEqual(actual['policy']['status'], 'completed')
        self.assertEqual(actual['state']['minute'], 3240)

    def test_parallel_same_step_and_external_intervention_blocks(self):
        barrier = threading.Barrier(2)
        def step():
            barrier.wait(timeout=5)
            return self.policy.step('run', 0)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.submit(step), pool.submit(step)
            self.assertEqual(a.result(timeout=10), b.result(timeout=10))
        self.assertEqual(self.policy.status('run')['next_index'], 1)
        self.store.set_paused('run', True)  # independent operator intervention
        result = self.policy.step('run', 1)
        self.assertEqual(result['outcome']['status'], 'blocked')
        self.assertEqual(result['outcome']['reason'], 'external state revision changed')
        self.assertEqual(self.policy.step('run', 1), result)
        self.assertEqual(self.store.inspect('run')['state']['agent']['location'], 'cottage')

    def test_process_killed_inside_transaction_rolls_back_and_resumes(self):
        with psycopg.connect(self.dsn) as conn:
            conn.execute("""CREATE FUNCTION delay_policy() RETURNS trigger AS $$
                BEGIN PERFORM pg_sleep(3); RETURN NEW; END; $$ LANGUAGE plpgsql""")
            conn.execute('CREATE TRIGGER slow_policy BEFORE INSERT ON policy_step_receipts FOR EACH ROW EXECUTE FUNCTION delay_policy()')
        app = 'hearth_crash_' + uuid.uuid4().hex[:12]
        child_dsn = make_conninfo(self.dsn, application_name=app)
        env = dict(os.environ, HEARTH_DSN=child_dsn)
        proc = subprocess.Popen([sys.executable, '-m', 'hearth.cli', '--operation', 'policy-step',
                                 '--run', 'run', '--step-index', '0'], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 8
            sleeping = False
            while time.monotonic() < deadline and proc.poll() is None:
                with psycopg.connect(DSN) as conn:
                    sleeping = bool(conn.execute("SELECT 1 FROM pg_stat_activity WHERE application_name = %s AND wait_event = 'PgSleep'", (app,)).fetchone())
                if sleeping:
                    break
                time.sleep(0.05)
            self.assertTrue(sleeping, 'child did not reach injected transaction boundary')
            proc.kill()
            proc.communicate(timeout=5)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5)
        self.assertEqual(self.policy.status('run')['next_index'], 0)
        self.assertTrue(self.store.inspect('run')['state']['paused'])
        with psycopg.connect(self.dsn) as conn:
            conn.execute('DROP TRIGGER slow_policy ON policy_step_receipts')
        result = DurablePolicy(PostgresStore(self.dsn)).run('run')
        self.assertEqual(result['policy']['status'], 'completed')
        self.assertEqual(result['state']['minute'], 3240)

    def test_plan_tampering_rejected_without_effect(self):
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE policy_runs SET plan = '[]'::jsonb WHERE run_id = 'run'")
        with self.assertRaisesRegex(RuntimeError, 'policy definition mismatch'):
            self.policy.step('run', 0)
        self.assertEqual(self.policy.status('run')['next_index'], 0)
        self.assertTrue(self.store.inspect('run')['state']['paused'])

    def test_initialization_failure_leaves_no_partial_run(self):
        with psycopg.connect(self.dsn) as conn:
            conn.execute("""CREATE FUNCTION reject_policy_init() RETURNS trigger AS $$
                BEGIN RAISE EXCEPTION 'injected'; END; $$ LANGUAGE plpgsql""")
            conn.execute('CREATE TRIGGER fail_policy_init BEFORE INSERT ON policy_runs FOR EACH ROW EXECUTE FUNCTION reject_policy_init()')
        with self.assertRaises(psycopg.Error):
            self.policy.create('failed', load_scenario(FIXTURE))
        with self.assertRaises(KeyError): self.store.inspect('failed')
        with self.assertRaises(KeyError): self.store.scenario_provenance('failed')
        with psycopg.connect(self.dsn) as conn:
            conn.execute('DROP TRIGGER fail_policy_init ON policy_runs')
        self.policy.create('failed', load_scenario(FIXTURE))
        self.assertEqual(self.policy.status('failed')['next_index'], 0)

    def test_cli_resume_across_separate_processes(self):
        env = dict(os.environ, HEARTH_DSN=self.dsn)
        command = [sys.executable, '-m', 'hearth.cli']
        step = subprocess.run(command + ['--operation', 'policy-step', '--run', 'run', '--step-index', '0'],
                              env=env, text=True, capture_output=True, check=True, timeout=15)
        self.assertIn('succeeded', step.stdout)
        resumed = subprocess.run(command + ['--operation', 'policy-run', '--run', 'run'],
                                 env=env, text=True, capture_output=True, check=True, timeout=30)
        import json
        result = json.loads(resumed.stdout)
        self.assertEqual(result['policy']['status'], 'completed')
        self.assertEqual(result['state']['minute'], 3240)
        again = subprocess.run(command + ['--operation', 'policy-run', '--run', 'run'],
                               env=env, text=True, capture_output=True, check=True, timeout=15)
        self.assertEqual(json.loads(again.stdout), result)

    def test_policy_v1_explicitly_selects_capability_versions(self):
        with patch('hearth.policy.Command', wraps=Command) as commands, \
             patch('hearth.policy.WorkRequest', wraps=WorkRequest) as work, \
             patch.object(self.store, '_advance_once_in_tx', wraps=self.store._advance_once_in_tx) as clock:
            for index in range(4):
                self.policy.step('run', index)
            self.assertEqual(commands.call_args.kwargs['version'], 1)
            self.assertEqual(work.call_args.kwargs['version'], 1)
            self.assertEqual(clock.call_args.kwargs['version'], 1)
        events = self.store.history('run')
        self.assertTrue(any(e.get('capability_version') == 1 and e['type'] == 'move' for e in events))
        self.assertTrue(any(e.get('capability_version') == 1 and e['type'] == 'work_started' for e in events))
        self.assertTrue(any(e.get('clock_capability_version') == 1 for e in events))
