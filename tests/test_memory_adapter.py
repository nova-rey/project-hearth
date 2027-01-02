import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from hearth.core import Agent, Command, World
from hearth.memory_adapter import InMemoryCommandAdapter
from hearth.ports import CommandExecutor

class MemoryAdapterTests(unittest.TestCase):
    def test_isolation_of_input_snapshots_receipts_and_runs(self):
        adapter = InMemoryCommandAdapter()
        self.assertIsInstance(adapter, CommandExecutor)
        world = World(Agent('a', 'home', 2), {'home': ('field',), 'field': ('home',)})
        adapter.create_run('one', world)
        adapter.create_run('two', world)
        world.agent.food = 99
        receipt = adapter.execute('one', Command('eat', 'a', 0, 'consume'))
        receipt.effects['food']['after'] = 99
        replay = adapter.execute('one', Command('eat', 'a', 0, 'consume'))
        self.assertEqual(replay.effects['food']['after'], 1)
        snapshot = adapter.inspect('one')
        snapshot['state']['agent']['food'] = 99
        self.assertEqual(adapter.inspect('one')['state']['agent']['food'], 1)
        self.assertEqual(adapter.inspect('two')['state']['agent']['food'], 2)

    def test_concurrent_duplicate_delivery_is_once_per_process(self):
        adapter = InMemoryCommandAdapter()
        adapter.create_run('run', World(Agent('a', 'home', 1), {'home': ()}))
        barrier = Barrier(2)
        command = Command('eat', 'a', 0, 'consume')
        def execute():
            barrier.wait(timeout=5)
            return adapter.execute('run', command)
        with ThreadPoolExecutor(max_workers=2) as pool:
            left, right = pool.submit(execute), pool.submit(execute)
            self.assertEqual(left.result(timeout=10), right.result(timeout=10))
        self.assertEqual(adapter.inspect('run')['state']['agent']['food'], 0)
