"""Durable, fixed two-day policy; no model-generated code or live adapter."""
from dataclasses import asdict
import hashlib
import json

import psycopg
from psycopg.types.json import Jsonb

from hearth.core import Command, _text
from hearth.postgres import PostgresStore
from hearth.scenario import parse_scenario
from hearth.work import WorkRequest

POLICY_VERSION = 'two_day_v1'


def compile_policy(scenario) -> list[dict]:
    home = scenario.world.agent.location
    site = scenario.work_site
    if site is None:
        raise ValueError('two-day policy requires explicit work rules')
    if site not in scenario.world.locations[home] or home not in scenario.world.locations[site]:
        raise ValueError('two-day policy needs a round-trip work site')
    if scenario.work_supply < 2 * scenario.work_yield:
        raise ValueError('two-day policy needs sufficient finite supply')
    steps = [{'kind': 'pause', 'value': False}]
    for day in (1, 2):
        steps += [
            {'kind': 'command', 'id': f'day-{day}-out', 'action': 'move', 'target': site},
            {'kind': 'work', 'id': f'day-{day}-work', 'duration': scenario.work_duration, 'quantity': scenario.work_yield},
            {'kind': 'clock', 'id': f'day-{day}-work-clock', 'minutes': scenario.work_duration},
            {'kind': 'command', 'id': f'day-{day}-eat', 'action': 'consume', 'target': ''},
            {'kind': 'command', 'id': f'day-{day}-rest', 'action': 'rest', 'target': ''},
            {'kind': 'command', 'id': f'day-{day}-home', 'action': 'move', 'target': home},
        ]
        if scenario.work_duration < 1440:
            steps.append({'kind': 'clock', 'id': f'day-{day}-idle-clock', 'minutes': 1440 - scenario.work_duration})
    steps.append({'kind': 'pause', 'value': True})
    return steps


class DurablePolicy:
    def __init__(self, store: PostgresStore):
        self.store = store

    def create(self, run_id: str, scenario) -> None:
        """Initialize the world, provenance, and immutable plan atomically."""
        _text(run_id, 'run ID')
        plan = compile_policy(scenario)
        with psycopg.connect(self.store.dsn) as conn:
            digest = self.store._insert_scenario_in_tx(conn, run_id, scenario)
            conn.execute('INSERT INTO policy_runs VALUES (%s,%s,%s,%s,0,0,%s,%s)',
                         (run_id, POLICY_VERSION, digest, Jsonb(plan), 'ready', ''))

    def status(self, run_id: str) -> dict:
        _text(run_id, 'run ID')
        with psycopg.connect(self.store.dsn) as conn:
            row = conn.execute('SELECT policy_version, next_index, expected_revision, status, reason FROM policy_runs WHERE run_id = %s', (run_id,)).fetchone()
            if row is None:
                raise KeyError('unknown policy run')
            return dict(zip(('policy_version', 'next_index', 'expected_revision', 'status', 'reason'), row))

    def step(self, run_id: str, expected_index: int) -> dict:
        """Commit one step, cursor and receipt together; duplicate index replays receipt."""
        _text(run_id, 'run ID')
        if type(expected_index) is not int or expected_index < 0:
            raise ValueError('invalid step index')
        with psycopg.connect(self.store.dsn) as conn:
            world = self.store._load_locked(conn, run_id)
            row = conn.execute('SELECT policy_version, scenario_sha256, plan, next_index, expected_revision, status, reason FROM policy_runs WHERE run_id = %s FOR UPDATE', (run_id,)).fetchone()
            if row is None:
                raise KeyError('unknown policy run')
            version, digest, plan, cursor, revision, status, reason = row
            if expected_index < cursor or (status == 'blocked' and expected_index == cursor):
                old = conn.execute('SELECT result FROM policy_step_receipts WHERE run_id = %s AND step_index = %s', (run_id, expected_index)).fetchone()
                if old is None:
                    raise RuntimeError('missing policy step receipt')
                return old[0]
            if expected_index != cursor or status != 'ready':
                raise ValueError('policy cursor or status mismatch')
            scenario_row = conn.execute('SELECT canonical_json, sha256 FROM run_scenarios WHERE run_id = %s', (run_id,)).fetchone()
            if not scenario_row or hashlib.sha256(scenario_row[0].encode()).hexdigest() != digest or scenario_row[1] != digest:
                raise RuntimeError('scenario provenance mismatch')
            scenario = parse_scenario(json.loads(scenario_row[0]))
            if version != POLICY_VERSION or plan != compile_policy(scenario) or cursor >= len(plan):
                raise RuntimeError('policy definition mismatch')
            step = plan[cursor]
            if world.revision != revision:
                outcome = {'status': 'blocked', 'reason': 'external state revision changed'}
            else:
                try:
                    with conn.transaction():  # savepoint: domain validation errors cannot leave partial effects
                        outcome = self._apply(conn, run_id, scenario.identity.id, revision, step)
                except ValueError as exc:
                    outcome = {'status': 'blocked', 'reason': str(exc)}
            if outcome['status'] == 'blocked':
                conn.execute("UPDATE policy_runs SET status = 'blocked', reason = %s WHERE run_id = %s", (outcome['reason'], run_id))
            else:
                updated = self.store._load_locked(conn, run_id)
                next_index = cursor + 1
                final_status = 'completed' if next_index == len(plan) else 'ready'
                conn.execute('UPDATE policy_runs SET next_index = %s, expected_revision = %s, status = %s WHERE run_id = %s',
                             (next_index, updated.revision, final_status, run_id))
            result = {'step_index': cursor, 'step': step, 'outcome': outcome}
            conn.execute('INSERT INTO policy_step_receipts VALUES (%s,%s,%s)', (run_id, cursor, Jsonb(result)))
            return result

    def _apply(self, conn, run_id: str, actor: str, revision: int, step: dict) -> dict:
        kind = step['kind']
        if kind == 'pause':
            self.store._set_paused_in_tx(conn, run_id, step['value'])
            return {'status': 'succeeded', 'paused': step['value']}
        if kind == 'command':
            receipt = self.store._execute_in_tx(conn, run_id, Command(step['id'], actor, revision, step['action'], step['target'], version=1))
            details = asdict(receipt)
            return {'status': 'succeeded' if receipt.status == 'succeeded' else 'blocked', 'reason': receipt.reason, 'receipt': details}
        if kind == 'work':
            receipt = self.store._start_work_in_tx(conn, run_id, WorkRequest(step['id'], actor, revision, step['duration'], step['quantity'], version=1))
            return {'status': 'succeeded' if receipt.status == 'pending' else 'blocked', 'reason': receipt.reason, 'receipt': asdict(receipt)}
        if kind == 'clock':
            receipt = self.store._advance_once_in_tx(conn, run_id, step['id'], revision, step['minutes'], version=1)
            return {'status': 'succeeded' if receipt['status'] == 'succeeded' else 'blocked', 'reason': receipt['reason'], 'receipt': receipt}
        raise ValueError('unsupported policy step')

    def run(self, run_id: str) -> dict:
        """Run bounded persisted steps; a later invocation resumes at the stored cursor."""
        for _ in range(32):
            status = self.status(run_id)
            if status['status'] == 'completed':
                return self.store.export_run(run_id)
            if status['status'] == 'blocked':
                raise RuntimeError(f"policy blocked: {status['reason']}")
            self.step(run_id, status['next_index'])
        raise RuntimeError('policy step bound exceeded')
