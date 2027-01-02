import unittest
from hearth.core import Agent, Command, World, MAX_CLOCK
from hearth.capabilities import CAPABILITIES, resolve_capability
from hearth.postgres import PostgresStore
from hearth.work import WorkRequest

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.world = World(Agent("a", "home", 1, hunger=1), {"home": ("field",), "field": ("home",)})

    def test_valid_move_and_duplicate(self):
        cmd = Command("1", "a", 0, "move", "field")
        first = self.world.execute(cmd)
        self.assertEqual(first.status, "succeeded")
        self.assertEqual(first, self.world.execute(cmd))
        self.assertEqual(len(self.world.events), 1)
        with self.assertRaises(ValueError):
            self.world.execute(Command("1", "a", 0, "move", "home"))
        with self.assertRaises(ValueError):
            self.world.execute(Command("1", "a", False, "move", "field"))

    def test_invalid_and_stale_do_not_mutate(self):
        self.assertEqual(self.world.execute(Command("1", "a", 0, "move", "unknown")).status, "rejected")
        self.assertEqual(self.world.execute(Command("2", "a", 1, "consume")).status, "rejected")
        self.assertEqual((self.world.agent.food, self.world.revision), (1, 0))
        self.assertEqual(self.world.events, [])

    def test_consume_finite_stock(self):
        self.assertEqual(self.world.execute(Command("1", "a", 0, "consume")).status, "succeeded")
        self.assertEqual(self.world.execute(Command("2", "a", 1, "consume")).status, "rejected")
        self.assertEqual(self.world.agent.food, 0)

    def test_paused_time(self):
        with self.assertRaises(ValueError): self.world.advance(1)
        self.world.set_paused(False)
        self.world.advance(60)
        self.assertEqual(self.world.minute, 60)
        with self.assertRaises(ValueError): self.world.advance(True)

    def test_invalid_scenario(self):
        with self.assertRaises(ValueError): World(Agent("a", "home", -1), {"home": ()})
        with self.assertRaises(ValueError): World(Agent("a", "home", 1), {"home": ("missing",)})

    def test_input_bounds_and_overflow_leave_state_unchanged(self):
        with self.assertRaises(ValueError): World(Agent('a', 'home', 1, hunger=True), {'home': ()})
        with self.assertRaises(ValueError): World(Agent('a', 'home', 1), {'home': ()}, paused=1)
        with self.assertRaises(ValueError): self.world.execute(Command('bad', 'a', True, 'rest'))
        with self.assertRaises(ValueError): self.world.execute(Command(' ', 'a', 0, 'rest'))
        self.assertEqual(self.world.revision, 0)
        boundary = World(Agent('a', 'home', 1), {'home': ()}, minute=MAX_CLOCK, paused=False)
        with self.assertRaises(ValueError): boundary.advance(1)
        self.assertEqual(boundary.minute, MAX_CLOCK)
        self.assertEqual(boundary.events, [])

    def test_store_rejects_malformed_inputs_before_connecting(self):
        store = PostgresStore('host=/does/not/exist connect_timeout=1')
        with self.assertRaises(ValueError): store.execute('run', Command('c', 'a', True, 'rest'))
        with self.assertRaises(ValueError): store.set_paused('run', 1)
        with self.assertRaises(ValueError): store.advance('run', True)
        with self.assertRaises(ValueError): store.start_work('run', WorkRequest('j', 'a', 0, 0, 1))

    def test_needs_progress_with_game_time_not_paused_or_step_size(self):
        left = World(Agent('a', 'home', 1), {'home': ()}, paused=False, needs_interval=360)
        right = World(Agent('a', 'home', 1), {'home': ()}, paused=False, needs_interval=360)
        left.advance(720)
        for _ in range(12): right.advance(60)
        self.assertEqual((left.agent.hunger, left.agent.fatigue), (2, 2))
        self.assertEqual((left.agent.hunger, left.agent.fatigue), (right.agent.hunger, right.agent.fatigue))
        right.set_paused(True)
        with self.assertRaises(ValueError): right.advance(360)
        self.assertEqual((right.agent.hunger, right.agent.fatigue), (2, 2))

    def test_versioned_capabilities_reject_unknown_version(self):
        bad = self.world.execute(Command('unknown-version', 'a', 0, 'consume', version=2))
        self.assertEqual(bad.status, 'rejected')
        self.assertEqual(self.world.agent.food, 1)
        self.assertEqual(self.world.revision, 0)
        with self.assertRaises(ValueError):
            self.world.execute(Command('bad-type', 'a', 0, 'rest', version=True))
        with self.assertRaises(ValueError):
            World(Agent('a', 'home', 1, currency=-1), {'home': ()})
        with self.assertRaises(ValueError):
            World(Agent('a', 'home', 1, currency=True), {'home': ()})

    def test_capability_catalog_boundaries(self):
        self.assertEqual(set(CAPABILITIES), {'move', 'consume', 'rest', 'wait', 'perform_work'})
        self.assertEqual(resolve_capability('wait', 1, 'clock_step').version, 1)
        self.assertIsNone(resolve_capability('wait', True, 'clock_step'))
        self.assertIsNone(resolve_capability('wait', 2, 'clock_step'))
        self.assertIsNone(resolve_capability('perform_work', 1, 'command'))
        with self.assertRaises(TypeError): CAPABILITIES['new'] = CAPABILITIES['move']

if __name__ == "__main__": unittest.main()
