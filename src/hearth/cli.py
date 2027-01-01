"""Small CPU-only demonstration, with no model or game."""
import argparse
import json
from dataclasses import asdict
from hearth.core import Agent, Command, World
from hearth.scenario import load_scenario


def main() -> None:
    parser = argparse.ArgumentParser(description='Run the fixed headless demonstration')
    parser.add_argument('--scenario', help='version 1 JSON scenario file')
    args = parser.parse_args()
    if args.scenario:
        scenario = load_scenario(args.scenario)
        world = scenario.world
    else:
        world = World(Agent('tessa', 'home', 1, hunger=1), {'home': ('field',), 'field': ('home',)})
    world.set_paused(False)
    world.advance(60)
    destinations = world.locations[world.agent.location]
    if not destinations:
        parser.error('demonstration requires an adjacent destination')
    receipt = world.execute(Command('demo-move', world.agent.id, world.revision, 'move', destinations[0]))
    print(json.dumps({'agent': asdict(world.agent), 'minute': world.minute,
                      'receipt': asdict(receipt), 'events': world.events}, sort_keys=True))

if __name__ == '__main__':
    main()
