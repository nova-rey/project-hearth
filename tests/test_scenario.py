import copy
import json
from pathlib import Path
import tempfile
import unittest
from hearth.scenario import load_scenario

FIXTURE = Path(__file__).resolve().parents[1] / 'scenarios/single_agent.json'

class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.scenario = json.loads(FIXTURE.read_text())

    def load(self, value):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scenario.json'
            path.write_text(json.dumps(value))
            return load_scenario(path)

    def test_reproducible_identity_and_start(self):
        first, second = load_scenario(FIXTURE), load_scenario(FIXTURE)
        self.assertEqual(first.identity, second.identity)
        self.assertEqual(first.world, second.world)
        self.assertEqual(first.world.agent.id, first.identity.id)
        self.assertTrue(first.world.paused)
        self.assertEqual(first.world.minute, 360)
        changed = copy.deepcopy(self.scenario)
        changed['seed'] += 1
        self.assertNotEqual(first.identity.id, self.load(changed).identity.id)

    def test_invalid_references_and_values(self):
        cases = [({'agent': {'food': -1}}, 'food'), ({'clock': {'minute': True}}, 'minute'),
                 ({'agent': {'location': 'unknown'}}, 'location')]
        for patch, label in cases:
            value = copy.deepcopy(self.scenario)
            for section, updates in patch.items(): value[section].update(updates)
            with self.subTest(label=label), self.assertRaises(ValueError): self.load(value)
        value = copy.deepcopy(self.scenario)
        value['locations']['field'] = ['unknown']
        with self.assertRaises(ValueError): self.load(value)
        value = copy.deepcopy(self.scenario)
        value['unexpected'] = True
        with self.assertRaises(ValueError): self.load(value)

    def test_duplicate_json_keys_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scenario.json'
            path.write_text('{"version":1,"version":1}')
            with self.assertRaises(ValueError): load_scenario(path)

class CurrencyScenarioTests(unittest.TestCase):
    def test_currency_defaults_and_bounds(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scenario.json'
            data = json.loads(FIXTURE.read_text())
            self.assertEqual(data['agent']['currency'], 20)
            del data['agent']['currency']
            path.write_text(json.dumps(data))
            self.assertEqual(load_scenario(path).world.agent.currency, 0)
            for invalid in (True, -1, 1_000_001):
                data['agent']['currency'] = invalid
                path.write_text(json.dumps(data))
                with self.subTest(value=invalid), self.assertRaises(ValueError):
                    load_scenario(path)
