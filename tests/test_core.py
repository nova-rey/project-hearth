import unittest
from hearth.core import Agent, Command, World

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

if __name__ == "__main__": unittest.main()
