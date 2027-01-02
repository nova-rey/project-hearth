"""Run the acceptance policy through fresh Python processes and PostgreSQL."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
import uuid

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from integration.test_postgres import DSN

FIXTURE = Path(__file__).resolve().parents[2] / 'scenarios/single_agent.json'

@unittest.skipUnless(DSN, 'HEARTH_TEST_DSN is required for real PostgreSQL tests')
class TwoDayTests(unittest.TestCase):
    def setUp(self):
        self.schema = 'hearth_two_day_' + uuid.uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(self.schema)))
        self.dsn = make_conninfo(DSN, options=f'-c search_path={self.schema}')

    def tearDown(self):
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(self.schema)))

    def cli(self, *args, check=True):
        env = dict(os.environ, HEARTH_DSN=self.dsn)
        return subprocess.run([sys.executable, '-m', 'hearth.cli', *args], env=env,
                              capture_output=True, text=True, check=check, timeout=30)

    def test_two_days_reproducible_export_and_process_restart(self):
        def run(name):
            return json.loads(self.cli('--operation', 'two-day', '--run', name,
                                       '--scenario', str(FIXTURE)).stdout)
        a, b = run('first'), run('second')
        a.pop('run_id'); b.pop('run_id')
        def normalized(result):
            value = dict(result)
            value['events'] = [{k: v for k, v in event.items() if k not in ('run_id', 'event_id', 'previous_event_id', 'caused_by_event_id')} for event in result['events']]
            return value
        self.assertEqual(normalized(a), normalized(b))
        self.assertEqual(a['state']['minute'], 360 + 2 * 1440)
        self.assertTrue(a['state']['paused'])
        self.assertEqual(a['state']['agent']['location'], 'cottage')
        self.assertEqual(a['state']['agent']['currency'], 20)
        self.assertEqual((a['state']['agent']['food'], a['work_sites'][0]['available']), (5, 0))
        self.assertEqual((a['state']['agent']['hunger'], a['state']['agent']['fatigue']), (7, 7))
        self.assertEqual([job['status'] for job in a['work_jobs']], ['completed', 'completed'])
        self.assertEqual(sum(event['quantity'] for event in a['events'] if event['type'] == 'work_completed'), 4)
        consume = [event for event in a['events'] if event['type'] == 'consume']
        self.assertEqual(len(consume), 2)
        self.assertTrue(all(event['effects']['food']['after'] == event['effects']['food']['before'] - 1 for event in consume))
        self.assertTrue(all('effects' in receipt for receipt in a['receipts']))
        self.assertEqual(sum(event['type'] == 'rest' for event in a['events']), 2)
        reopened = json.loads(self.cli('--operation', 'export', '--run', 'first').stdout)
        reopened.pop('run_id')
        self.assertEqual(reopened, a)
        blocked = self.cli('--operation', 'step', '--run', 'first', '--minutes', '60', '--step-id', 'blocked', '--expected-revision', str(a['revision']), check=False)
        self.assertEqual(json.loads(blocked.stdout)['reason'], 'clock paused')
        self.assertEqual(json.loads(self.cli('--operation', 'inspect', '--run', 'first').stdout)['state'], a['state'])

    def test_init_resume_step_survives_separate_processes(self):
        self.cli('--operation', 'init', '--run', 'fresh', '--scenario', str(FIXTURE))
        initial = json.loads(self.cli('--operation', 'inspect', '--run', 'fresh').stdout)
        self.assertTrue(initial['state']['paused'])
        self.cli('--operation', 'resume', '--run', 'fresh')
        step = json.loads(self.cli('--operation', 'step', '--run', 'fresh', '--minutes', '60', '--step-id', 'step-1', '--expected-revision', '1').stdout)
        self.assertEqual(step['status'], 'succeeded')
        duplicate = json.loads(self.cli('--operation', 'step', '--run', 'fresh', '--minutes', '60', '--step-id', 'step-1', '--expected-revision', '1').stdout)
        self.assertEqual(step, duplicate)
        self.cli('--operation', 'pause', '--run', 'fresh')
        resumed = json.loads(self.cli('--operation', 'inspect', '--run', 'fresh').stdout)
        self.assertEqual(resumed['state']['minute'], 420)
        self.assertTrue(resumed['state']['paused'])
