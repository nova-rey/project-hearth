"""PostgreSQL persistence for the small headless prototype.

A single run row is the serialization boundary. This is not a game bridge,
lease queue, or a complete M1 implementation.
"""
from dataclasses import asdict
import json
from importlib.resources import files

import psycopg
from psycopg.types.json import Jsonb

from hearth.core import Agent, Command, Receipt, World

class PostgresStore:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def migrate(self) -> None:
        """Apply the initial migration once under a transaction-scoped lock."""
        sql = files('hearth').joinpath('migrations/001_initial.sql').read_text()
        with psycopg.connect(self.dsn) as conn:
            conn.execute('SELECT pg_advisory_xact_lock(721642901)')
            present = conn.execute("SELECT to_regclass('schema_migrations')").fetchone()[0]
            if present is None:
                conn.execute(sql)
            else:
                versions = [row[0] for row in conn.execute('SELECT version FROM schema_migrations ORDER BY version')]
                if versions != [1]:
                    raise RuntimeError(f'unsupported schema versions: {versions}')

    @staticmethod
    def _snapshot(world: World) -> dict:
        return {'agent': asdict(world.agent), 'locations': world.locations,
                'minute': world.minute, 'paused': world.paused}

    @staticmethod
    def _world(state: dict, revision: int) -> World:
        return World(Agent(**state['agent']),
                     {key: tuple(value) for key, value in state['locations'].items()},
                     minute=state['minute'], paused=state['paused'], revision=revision)

    def create_run(self, run_id: str, world: World) -> None:
        if not run_id or world.revision != 0 or world.events or world.receipts:
            raise ValueError('run must be new and have a non-empty ID')
        with psycopg.connect(self.dsn) as conn:
            conn.execute('INSERT INTO runs (run_id, state, revision) VALUES (%s, %s, %s)',
                         (run_id, Jsonb(self._snapshot(world)), world.revision))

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
            conn.execute('INSERT INTO events (run_id, sequence, event) VALUES (%s, %s, %s)',
                         (run_id, event['revision'], Jsonb(event)))

    def inspect(self, run_id: str) -> dict:
        with psycopg.connect(self.dsn) as conn:
            row = conn.execute('SELECT state, revision FROM runs WHERE run_id = %s', (run_id,)).fetchone()
            if row is None:
                raise KeyError('unknown run')
            return {'state': row[0], 'revision': row[1]}

    def history(self, run_id: str) -> list[dict]:
        with psycopg.connect(self.dsn) as conn:
            return [row[0] for row in conn.execute('SELECT event FROM events WHERE run_id = %s ORDER BY sequence', (run_id,))]

    def execute(self, run_id: str, command: Command) -> Receipt:
        with psycopg.connect(self.dsn) as conn:
            world = self._load_locked(conn, run_id)
            existing = conn.execute('SELECT command, receipt FROM receipts WHERE run_id = %s AND command_id = %s',
                                    (run_id, command.id)).fetchone()
            if existing is not None:
                if json.dumps(existing[0], sort_keys=True) != json.dumps(asdict(command), sort_keys=True):
                    raise ValueError('command ID reused with different payload')
                return Receipt(**existing[1])
            receipt = world.execute(command)
            self._save(conn, run_id, world)
            conn.execute('INSERT INTO receipts (run_id, command_id, command, receipt) VALUES (%s, %s, %s, %s)',
                         (run_id, command.id, Jsonb(asdict(command)), Jsonb(asdict(receipt))))
            return receipt

    def set_paused(self, run_id: str, paused: bool) -> None:
        with psycopg.connect(self.dsn) as conn:
            world = self._load_locked(conn, run_id)
            world.set_paused(paused)
            self._save(conn, run_id, world)

    def advance(self, run_id: str, minutes: int) -> None:
        with psycopg.connect(self.dsn) as conn:
            world = self._load_locked(conn, run_id)
            world.advance(minutes)
            self._save(conn, run_id, world)
