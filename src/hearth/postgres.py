"""PostgreSQL persistence for the small headless prototype.

A single run row is the serialization boundary. This is not a game bridge,
lease queue, or a complete M1 implementation.
"""
from dataclasses import asdict
import hashlib
import json
from importlib.resources import files

import psycopg
from psycopg.types.json import Jsonb

from hearth.core import Agent, Command, MAX_AMOUNT, MAX_CLOCK, Receipt, World, _text, validate_command
from hearth.capabilities import resolve_capability
from hearth.work import WorkReceipt, WorkRequest

class PostgresStore:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def migrate(self) -> None:
        """Verify immutable migration checksums and upgrade under one transaction."""
        manifest = ((1, '001_initial.sql', '525d52ead172275cb68e5197ce4c719e301a2e21ee1415ccc087967fa1c54060'),
                    (2, '002_timed_work.sql', 'e66f0d4022851e1024ae044f00bf8316e6cd001b447505126067c6570a9292e2'),
                    (3, '003_scenario_provenance.sql', '98524b10ac122a72d811799078bd05840efc3996b19237f0f58ea07471e94779'),
                    (4, '004_clock_steps.sql', 'a7ee07b70973eb2f107deb3e639b9be0a25a2f63c86039d525a94aa022fd70fb'),
                    (5, '005_policy_progress.sql', '6dafa41b8f8381e73c7d28e055d857f6cce7d3873559c1a60018eeb0251f63f3'),
                    (6, '006_scenario_v2.sql', 'aaea25db540560124882042150c77d6776f967a1ad167d0ef4621d509b76d53c'),
                    (7, '007_event_provenance.sql', 'cced4e2083303068c9ed17e20ddd01b1a823ed45fc9ba26a19d183eade2b7900'))
        migration_sql = []
        for version, name, expected in manifest:
            content = files('hearth').joinpath('migrations', name).read_bytes()
            if hashlib.sha256(content).hexdigest() != expected:
                raise RuntimeError(f'migration {version} checksum mismatch')
            migration_sql.append(content.decode('utf-8'))
        with psycopg.connect(self.dsn) as conn:
            conn.execute('SELECT pg_advisory_xact_lock(721642901)')
            present = conn.execute("SELECT to_regclass('schema_migrations')").fetchone()[0]
            versions = [] if present is None else [row[0] for row in conn.execute(
                'SELECT version FROM schema_migrations ORDER BY version')]
            if versions != list(range(1, len(versions) + 1)) or len(versions) > len(manifest):
                raise RuntimeError(f'unsupported schema versions: {versions}')
            if not versions:
                conn.execute(migration_sql[0])
                versions = [1]
            has_checksum = conn.execute("""SELECT EXISTS (SELECT 1 FROM information_schema.columns
                WHERE table_schema = current_schema() AND table_name = 'schema_migrations' AND column_name = 'checksum')""").fetchone()[0]
            if not has_checksum:
                if versions != [1]:
                    raise RuntimeError('unverified migration history')
                # Legacy v1 recorded no digest. This is a one-time trust-on-upgrade baseline.
                conn.execute('ALTER TABLE schema_migrations ADD COLUMN checksum text')
                conn.execute('UPDATE schema_migrations SET checksum = %s WHERE version = 1', (manifest[0][2],))
            else:
                rows = conn.execute('SELECT version, checksum FROM schema_migrations ORDER BY version').fetchall()
                if rows != [(v, manifest[v - 1][2]) for v in versions]:
                    raise RuntimeError('applied migration checksum mismatch')
            if len(versions) < len(manifest):
                conn.execute('ALTER TABLE schema_migrations ALTER COLUMN checksum DROP NOT NULL')
                for index in range(len(versions), len(manifest)):
                    conn.execute(migration_sql[index])
                    conn.execute('UPDATE schema_migrations SET checksum = %s WHERE version = %s',
                                 (manifest[index][2], manifest[index][0]))
            conn.execute('ALTER TABLE schema_migrations ALTER COLUMN checksum SET NOT NULL')

    @staticmethod
    def _snapshot(world: World) -> dict:
        return {'agent': asdict(world.agent), 'locations': world.locations,
                'minute': world.minute, 'paused': world.paused, 'needs_interval': world.needs_interval}

    @staticmethod
    def _world(state: dict, revision: int) -> World:
        return World(Agent(**state['agent']),
                     {key: tuple(value) for key, value in state['locations'].items()},
                     minute=state['minute'], paused=state['paused'], revision=revision,
                     needs_interval=state.get('needs_interval'))

    @staticmethod
    def _insert_run(conn, run_id: str, world: World, work_sites: dict[str, tuple[str, int]] | None) -> None:
        _text(run_id, 'run ID')
        if not isinstance(world, World):
            raise ValueError('invalid world')
        world.__post_init__()
        if world.revision != 0 or world.events or world.receipts:
            raise ValueError('run must be new and have a non-empty ID')
        sites = work_sites or {}
        for location, (actor, quantity) in sites.items():
            if location not in world.locations or actor != world.agent.id:
                raise ValueError('invalid work site or authorized actor')
            if type(quantity) is not int or not 0 <= quantity <= MAX_AMOUNT:
                raise ValueError('invalid work site supply')
        conn.execute('INSERT INTO runs (run_id, state, revision) VALUES (%s, %s, %s)',
                     (run_id, Jsonb(PostgresStore._snapshot(world)), world.revision))
        for location, (actor, quantity) in sites.items():
            conn.execute('INSERT INTO work_sites VALUES (%s, %s, %s, %s)',
                         (run_id, location, actor, quantity))

    def create_run(self, run_id: str, world: World, work_sites: dict[str, tuple[str, int]] | None = None) -> None:
        with psycopg.connect(self.dsn) as conn:
            self._insert_run(conn, run_id, world, work_sites)

    def _insert_scenario_in_tx(self, conn, run_id: str, scenario) -> str:
        from hearth.scenario import Scenario, parse_scenario
        _text(run_id, 'run ID')
        if not isinstance(scenario, Scenario):
            raise ValueError('invalid scenario')
        try:
            verified = parse_scenario(json.loads(scenario.canonical_json))
        except (TypeError, ValueError) as exc:
            raise ValueError('invalid scenario snapshot') from exc
        if verified != scenario:
            raise ValueError('scenario snapshot and initial state differ')
        digest = hashlib.sha256(scenario.canonical_json.encode('utf-8')).hexdigest()
        sites = {} if scenario.work_site is None else {scenario.work_site: (scenario.identity.id, scenario.work_supply)}
        self._insert_run(conn, run_id, scenario.world, sites)
        conn.execute('INSERT INTO run_scenarios VALUES (%s,%s,%s,%s,%s,%s)',
                     (run_id, scenario.scenario_id, scenario.version, scenario.seed,
                      scenario.canonical_json, digest))
        return digest

    def create_scenario_run(self, run_id: str, scenario) -> None:
        """Persist a verified initial scenario and world in the same transaction."""
        with psycopg.connect(self.dsn) as conn:
            self._insert_scenario_in_tx(conn, run_id, scenario)

    def scenario_provenance(self, run_id: str) -> dict:
        _text(run_id, 'run ID')
        with psycopg.connect(self.dsn) as conn:
            row = conn.execute('SELECT scenario_id, version, seed, canonical_json, sha256 FROM run_scenarios WHERE run_id = %s', (run_id,)).fetchone()
            if row is None:
                raise KeyError('unknown run or no scenario provenance')
            if hashlib.sha256(row[3].encode('utf-8')).hexdigest() != row[4]:
                raise RuntimeError('scenario snapshot checksum mismatch')
            return dict(zip(('scenario_id', 'version', 'seed', 'canonical_json', 'sha256'), row))

    @staticmethod
    def _load_locked(conn, run_id: str) -> World:
        row = conn.execute('SELECT state, revision FROM runs WHERE run_id = %s FOR UPDATE', (run_id,)).fetchone()
        if row is None:
            raise KeyError('unknown run')
        return PostgresStore._world(row[0], row[1])

    @staticmethod
    def _save(conn, run_id: str, world: World) -> None:
        conn.execute('UPDATE runs SET state = %s, revision = %s WHERE run_id = %s',
                     (Jsonb(PostgresStore._snapshot(world)), world.revision, run_id))
        for event in world.events:
            sequence = event['revision']
            previous = None
            if sequence > 1:
                row = conn.execute("SELECT event->>'event_id' FROM events WHERE run_id = %s AND sequence = %s",
                                   (run_id, sequence - 1)).fetchone()
                previous = f'{run_id}#{sequence - 1}'
                if row is None or row[0] != previous:
                    raise RuntimeError('missing previous event or invalid event ID')
            job_id = event.get('job_id')
            caused_by = None
            if job_id and event['type'] in ('work_completed', 'work_cancelled'):
                row = conn.execute("""SELECT sequence, event->>'event_id' FROM events WHERE run_id = %s
                    AND event->>'type' = 'work_started' AND event->>'job_id' = %s
                    AND sequence < %s ORDER BY sequence DESC LIMIT 1""", (run_id, job_id, sequence)).fetchone()
                if row is None or row[1] != f'{run_id}#{row[0]}':
                    raise RuntimeError('missing work start event or invalid event ID')
                caused_by = row[1]
            if 'clock_step_id' in event:
                cause = {'type': 'clock_step', 'id': event['clock_step_id']}
            elif 'command_id' in event:
                cause = {'type': 'command', 'id': event['command_id']}
            elif job_id:
                cause = {'type': 'work_job', 'id': job_id}
            else:
                cause = {'type': 'operator', 'id': None}
            enriched = {**event, 'event_id': f'{run_id}#{sequence}', 'run_id': run_id,
                        'sequence': sequence, 'previous_event_id': previous,
                        'caused_by_event_id': caused_by, 'causation': cause,
                        'correlation_id': job_id or event.get('command_id') or event.get('clock_step_id')}
            conn.execute('INSERT INTO events (run_id, sequence, event) VALUES (%s, %s, %s)',
                         (run_id, sequence, Jsonb(enriched)))

    def inspect(self, run_id: str) -> dict:
        _text(run_id, 'run ID')
        with psycopg.connect(self.dsn) as conn:
            row = conn.execute('SELECT state, revision FROM runs WHERE run_id = %s', (run_id,)).fetchone()
            if row is None:
                raise KeyError('unknown run')
            return {'state': row[0], 'revision': row[1]}

    def export_run(self, run_id: str) -> dict:
        """Read one consistent operator snapshot; not an agent-scoped facade."""
        _text(run_id, 'run ID')
        with psycopg.connect(self.dsn) as conn:
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            run = conn.execute('SELECT state, revision FROM runs WHERE run_id = %s', (run_id,)).fetchone()
            if run is None:
                raise KeyError('unknown run')
            scenario = conn.execute('SELECT scenario_id, version, seed, canonical_json, sha256 FROM run_scenarios WHERE run_id = %s', (run_id,)).fetchone()
            if scenario and hashlib.sha256(scenario[3].encode('utf-8')).hexdigest() != scenario[4]:
                raise RuntimeError('scenario snapshot checksum mismatch')
            events = [r[0] for r in conn.execute('SELECT event FROM events WHERE run_id = %s ORDER BY sequence', (run_id,))]
            receipts = [r[0] for r in conn.execute('SELECT receipt FROM receipts WHERE run_id = %s ORDER BY command_id', (run_id,))]
            clock_receipts = [r[0] for r in conn.execute('SELECT receipt FROM clock_steps WHERE run_id = %s ORDER BY step_id', (run_id,))]
            jobs = [dict(zip(('job_id', 'status', 'reason', 'location', 'due_minute', 'quantity'), r))
                    for r in conn.execute('SELECT job_id,status,reason,location,due_minute,quantity FROM work_jobs WHERE run_id = %s ORDER BY job_id', (run_id,))]
            for job in jobs:
                job['effects'] = self._work_receipt(job['job_id'], job['status'], job['reason'], job['due_minute'], job['quantity']).effects
            sites = [dict(zip(('location', 'authorized_actor', 'available'), r))
                     for r in conn.execute('SELECT location,authorized_actor,available FROM work_sites WHERE run_id = %s ORDER BY location', (run_id,))]
            policy_row = conn.execute('SELECT policy_version, next_index, expected_revision, status, reason FROM policy_runs WHERE run_id = %s', (run_id,)).fetchone()
            policy = dict(zip(('policy_version', 'next_index', 'expected_revision', 'status', 'reason'), policy_row)) if policy_row else None
            policy_receipts = [r[0] for r in conn.execute('SELECT result FROM policy_step_receipts WHERE run_id = %s ORDER BY step_index', (run_id,))]
            provenance = dict(zip(('scenario_id', 'version', 'seed', 'canonical_json', 'sha256'), scenario)) if scenario else None
            return {'run_id': run_id, 'state': run[0], 'revision': run[1], 'scenario': provenance,
                    'events': events, 'receipts': receipts, 'clock_receipts': clock_receipts, 'work_jobs': jobs, 'work_sites': sites,
                    'policy': policy, 'policy_receipts': policy_receipts}

    def history(self, run_id: str) -> list[dict]:
        _text(run_id, 'run ID')
        with psycopg.connect(self.dsn) as conn:
            return [row[0] for row in conn.execute('SELECT event FROM events WHERE run_id = %s ORDER BY sequence', (run_id,))]

    def execute(self, run_id: str, command: Command) -> Receipt:
        _text(run_id, 'run ID')
        validate_command(command)
        with psycopg.connect(self.dsn) as conn:
            return self._execute_in_tx(conn, run_id, command)

    def _execute_in_tx(self, conn, run_id: str, command: Command):
        world = self._load_locked(conn, run_id)
        existing = conn.execute('SELECT command, receipt FROM receipts WHERE run_id = %s AND command_id = %s',
                                (run_id, command.id)).fetchone()
        if existing is not None:
            stored = {'version': 1, **existing[0]}
            if json.dumps(stored, sort_keys=True) != json.dumps(asdict(command), sort_keys=True):
                raise ValueError('command ID reused with different payload')
            return Receipt(**existing[1])
        if conn.execute('SELECT 1 FROM clock_steps WHERE run_id = %s AND step_id = %s', (run_id, command.id)).fetchone():
            raise ValueError('command ID reused for a clock step')
        if conn.execute('SELECT 1 FROM work_jobs WHERE run_id = %s AND job_id = %s',
                        (run_id, command.id)).fetchone():
            raise ValueError('command ID reused for a work job')
        if conn.execute("SELECT 1 FROM work_jobs WHERE run_id = %s AND status = 'pending'", (run_id,)).fetchone():
            receipt = Receipt(command.id, 'rejected', 'actor busy', world.revision)
        else:
            receipt = world.execute(command)
        self._save(conn, run_id, world)
        conn.execute('INSERT INTO receipts (run_id, command_id, command, receipt) VALUES (%s, %s, %s, %s)',
                     (run_id, command.id, Jsonb(asdict(command)), Jsonb(asdict(receipt))))
        return receipt

    def set_paused(self, run_id: str, paused: bool) -> None:
        _text(run_id, 'run ID')
        if type(paused) is not bool:
            raise ValueError('invalid pause flag')
        with psycopg.connect(self.dsn) as conn:
            return self._set_paused_in_tx(conn, run_id, paused)

    def _set_paused_in_tx(self, conn, run_id: str, paused: bool):
        world = self._load_locked(conn, run_id)
        world.set_paused(paused)
        self._save(conn, run_id, world)

    @staticmethod
    def _event(world: World, kind: str, job_id: str, **details) -> None:
        world._revision_available()
        world.revision += 1
        world.events.append({'type': kind, 'job_id': job_id,
                             'minute': world.minute, 'revision': world.revision, **details})

    @staticmethod
    def _work_receipt(job_id: str, status: str, reason: str, due: int | None, quantity: int | None) -> WorkReceipt:
        effects = {}
        if status == 'pending':
            effects = {'site_available': -quantity, 'reserved_supply': quantity}
        elif status == 'completed':
            effects = {'reserved_supply': -quantity, 'food': quantity}
        elif status == 'cancelled':
            effects = {'reserved_supply': -quantity, 'site_available': quantity}
        return WorkReceipt(job_id, status, reason, due, effects)

    def start_work(self, run_id: str, request: WorkRequest) -> WorkReceipt:
        _text(run_id, 'run ID')
        if not isinstance(request, WorkRequest):
            raise ValueError('invalid work request')
        _text(request.id, 'work ID')
        _text(request.actor, 'actor')
        if type(request.expected_revision) is not int or not 0 <= request.expected_revision <= MAX_CLOCK:
            raise ValueError('invalid revision')
        if type(request.duration) is not int or not 1 <= request.duration <= 1440:
            raise ValueError('invalid duration')
        if type(request.quantity) is not int or not 1 <= request.quantity <= MAX_AMOUNT:
            raise ValueError('invalid quantity')
        if type(request.version) is not int or not 1 <= request.version <= MAX_CLOCK:
            raise ValueError('invalid capability version')
        with psycopg.connect(self.dsn) as conn:
            return self._start_work_in_tx(conn, run_id, request)

    def _start_work_in_tx(self, conn, run_id: str, request: WorkRequest):
        world = self._load_locked(conn, run_id)
        old = conn.execute('SELECT request, status, reason, due_minute, quantity FROM work_jobs WHERE run_id = %s AND job_id = %s',
                           (run_id, request.id)).fetchone()
        if old:
            stored = {'version': 1, **old[0]}
            if json.dumps(stored, sort_keys=True) != json.dumps(asdict(request), sort_keys=True):
                raise ValueError('work ID reused with different payload')
            return self._work_receipt(request.id, old[1], old[2], old[3], old[4])
        if conn.execute('SELECT 1 FROM receipts WHERE run_id = %s AND command_id = %s', (run_id, request.id)).fetchone():
            raise ValueError('work ID reused for a command')
        if conn.execute('SELECT 1 FROM clock_steps WHERE run_id = %s AND step_id = %s', (run_id, request.id)).fetchone():
            raise ValueError('work ID reused for a clock step')
        site = conn.execute('SELECT authorized_actor, available FROM work_sites WHERE run_id = %s AND location = %s',
                            (run_id, world.agent.location)).fetchone()
        reason = ''
        if request.actor != world.agent.id:
            reason = 'unknown actor'
        elif type(request.expected_revision) is not int or request.expected_revision != world.revision:
            reason = 'stale revision'
        elif type(request.duration) is not int or not 1 <= request.duration <= 1440:
            reason = 'invalid duration'
        elif type(request.quantity) is not int or not 1 <= request.quantity <= MAX_AMOUNT:
            reason = 'invalid quantity'
        elif resolve_capability('perform_work', request.version, 'work_job') is None:
            reason = 'unsupported capability version'
        elif world.minute + request.duration > 2**63 - 1:
            reason = 'clock overflow'
        elif world.paused:
            reason = 'clock paused'
        elif conn.execute("SELECT 1 FROM work_jobs WHERE run_id = %s AND status = 'pending'", (run_id,)).fetchone():
            reason = 'actor busy'
        elif not site or site[0] != request.actor:
            reason = 'work unavailable'
        elif site[1] < request.quantity:
            reason = 'insufficient supply'
        elif world.agent.food + request.quantity > MAX_AMOUNT:
            reason = 'capacity exceeded'
        due = None if reason else world.minute + request.duration
        status = 'rejected' if reason else 'pending'
        location = None if reason else world.agent.location
        if not reason:
            conn.execute('UPDATE work_sites SET available = available - %s WHERE run_id = %s AND location = %s',
                         (request.quantity, run_id, location))
            self._event(world, 'work_started', request.id, location=location, quantity=request.quantity, due_minute=due, capability_version=request.version)
            self._save(conn, run_id, world)
        conn.execute('INSERT INTO work_jobs VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
                     (run_id, request.id, Jsonb(asdict(request)), status, reason, location, due,
                      None if reason else request.quantity))
        return self._work_receipt(request.id, status, reason, due, None if reason else request.quantity)

    def work_receipt(self, run_id: str, job_id: str) -> WorkReceipt:
        _text(run_id, 'run ID')
        _text(job_id, 'work ID')
        with psycopg.connect(self.dsn) as conn:
            row = conn.execute('SELECT status, reason, due_minute, quantity FROM work_jobs WHERE run_id = %s AND job_id = %s',
                               (run_id, job_id)).fetchone()
            if row is None:
                raise KeyError('unknown work job')
            return self._work_receipt(job_id, *row)

    def cancel_work(self, run_id: str, job_id: str) -> WorkReceipt:
        """Operator cancellation; repeated cancellation cannot restore supply twice."""
        _text(run_id, 'run ID')
        _text(job_id, 'work ID')
        with psycopg.connect(self.dsn) as conn:
            world = self._load_locked(conn, run_id)
            row = conn.execute('SELECT status, reason, due_minute, location, quantity FROM work_jobs WHERE run_id = %s AND job_id = %s',
                               (run_id, job_id)).fetchone()
            if row is None:
                raise KeyError('unknown work job')
            if row[0] == 'pending':
                conn.execute('UPDATE work_sites SET available = available + %s WHERE run_id = %s AND location = %s',
                             (row[4], run_id, row[3]))
                conn.execute("UPDATE work_jobs SET status = 'cancelled', reason = 'operator cancelled' WHERE run_id = %s AND job_id = %s",
                             (run_id, job_id))
                self._event(world, 'work_cancelled', job_id, location=row[3], quantity=row[4])
                self._save(conn, run_id, world)
                return self._work_receipt(job_id, 'cancelled', 'operator cancelled', row[2], row[4])
            return self._work_receipt(job_id, row[0], row[1], row[2], row[4])

    def _advance_locked(self, conn, run_id: str, world: World, minutes: int, step_id: str | None = None, version: int = 1) -> None:
        if world.paused:
            raise ValueError('clock is paused')
        end = world.minute + minutes
        if end > MAX_CLOCK:
            raise ValueError('clock overflow')
        due = conn.execute("SELECT job_id, due_minute, quantity, location FROM work_jobs WHERE run_id = %s AND status = 'pending' AND due_minute <= %s ORDER BY due_minute, job_id", (run_id, end)).fetchall()
        for job_id, at, quantity, location in due:
            if at > world.minute:
                world.advance(at - world.minute)
            world.agent.food += quantity
            self._event(world, 'work_completed', job_id, location=location, quantity=quantity)
            conn.execute("UPDATE work_jobs SET status = 'completed' WHERE run_id = %s AND job_id = %s", (run_id, job_id))
        if end > world.minute:
            world.advance(end - world.minute)
        if step_id is not None:
            for event in world.events:
                event['clock_step_id'] = step_id
                event['clock_capability_version'] = version
        self._save(conn, run_id, world)

    def advance(self, run_id: str, minutes: int) -> None:
        """Legacy unkeyed operator step. Do not retry after unknown outcome."""
        _text(run_id, 'run ID')
        if type(minutes) is not int or not 0 < minutes <= 1440:
            raise ValueError('invalid minutes')
        with psycopg.connect(self.dsn) as conn:
            world = self._load_locked(conn, run_id)
            self._advance_locked(conn, run_id, world, minutes)

    def advance_once(self, run_id: str, step_id: str, expected_revision: int, minutes: int, version: int = 1) -> dict:
        """Commit one uniquely keyed game-time step and its receipt atomically."""
        _text(run_id, 'run ID')
        _text(step_id, 'clock step ID')
        if type(minutes) is not int or not 0 < minutes <= 1440:
            raise ValueError('invalid minutes')
        if type(expected_revision) is not int or not 0 <= expected_revision <= MAX_CLOCK:
            raise ValueError('invalid revision')
        if type(version) is not int or not 1 <= version <= MAX_CLOCK:
            raise ValueError('invalid capability version')
        with psycopg.connect(self.dsn) as conn:
            return self._advance_once_in_tx(conn, run_id, step_id, expected_revision, minutes, version)

    def _advance_once_in_tx(self, conn, run_id: str, step_id: str, expected_revision: int, minutes: int, version: int = 1):
        request = {'expected_revision': expected_revision, 'minutes': minutes, 'version': version}
        world = self._load_locked(conn, run_id)
        old = conn.execute('SELECT request, receipt FROM clock_steps WHERE run_id = %s AND step_id = %s',
                           (run_id, step_id)).fetchone()
        if old:
            if {'version': 1, **old[0]} != request:
                raise ValueError('clock step ID reused with different payload')
            return old[1]
        if conn.execute('SELECT 1 FROM receipts WHERE run_id = %s AND command_id = %s', (run_id, step_id)).fetchone():
            raise ValueError('clock step ID reused for a command')
        if conn.execute('SELECT 1 FROM work_jobs WHERE run_id = %s AND job_id = %s', (run_id, step_id)).fetchone():
            raise ValueError('clock step ID reused for a work job')
        reason = ''
        if expected_revision != world.revision:
            reason = 'stale revision'
        elif resolve_capability('wait', version, 'clock_step') is None:
            reason = 'unsupported capability version'
        elif world.paused:
            reason = 'clock paused'
        elif world.minute + minutes > MAX_CLOCK:
            reason = 'clock overflow'
        before = {'minute': world.minute, 'agent': asdict(world.agent)}
        if not reason:
            self._advance_locked(conn, run_id, world, minutes, step_id, version)
        after = {'minute': world.minute, 'agent': asdict(world.agent)}
        receipt = {'step_id': step_id, 'status': 'rejected' if reason else 'succeeded',
                   'reason': reason, 'revision': world.revision, 'capability_version': version,
                   'effects': {} if reason else {'before': before, 'after': after}}
        conn.execute('INSERT INTO clock_steps VALUES (%s,%s,%s,%s)', (run_id, step_id, Jsonb(request), Jsonb(receipt)))
        return receipt
