"""Immediate-command conformance, not a physical or scheduler adapter test."""
from dataclasses import asdict
import unittest
import uuid

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from hearth.core import Agent, Command, World
from hearth.memory_adapter import InMemoryCommandAdapter
from hearth.ports import CommandExecutor
from hearth.postgres import PostgresStore
from integration.test_postgres import DSN

@unittest.skipUnless(DSN, 'HEARTH_TEST_DSN is required for real PostgreSQL tests')
class AdapterContractTests(unittest.TestCase):
    def setUp(self):
        self.schema = 'hearth_contract_' + uuid.uuid4().hex
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(self.schema)))
        self.dsn = make_conninfo(DSN, options=f'-c search_path={self.schema}')
        self.database = PostgresStore(self.dsn)
        self.database.migrate()

    def tearDown(self):
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(self.schema)))

    def test_immediate_command_semantics_match(self):
        memory = InMemoryCommandAdapter()
        for adapter in (memory, self.database):
            self.assertIsInstance(adapter, CommandExecutor)
            adapter.create_run('run', World(Agent('a', 'home', 1, currency=4),
                                           {'home': ('field',), 'field': ('home',)}))
        commands = [Command('invalid', 'a', 0, 'move', 'missing'),
                    Command('move', 'a', 0, 'move', 'field'),
                    Command('stale', 'a', 0, 'consume'),
                    Command('eat', 'a', 1, 'consume'),
                    Command('eat', 'a', 1, 'consume'),
                    Command('empty', 'a', 2, 'consume'),
                    Command('unsupported', 'a', 2, 'rest', version=2)]
        for command in commands:
            with self.subTest(command=command.id):
                self.assertEqual(asdict(memory.execute('run', command)), asdict(self.database.execute('run', command)))
                self.assertEqual(memory.inspect('run'), self.database.inspect('run'))
        with self.assertRaises(ValueError): memory.execute('run', Command('eat', 'a', 1, 'rest'))
        with self.assertRaises(ValueError): self.database.execute('run', Command('eat', 'a', 1, 'rest'))
        self.assertEqual(memory.inspect('run')['state']['agent']['currency'], 4)
