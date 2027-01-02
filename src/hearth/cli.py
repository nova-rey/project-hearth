"""Operator commands and a small headless demo; no model or game."""
import argparse
import json
import os
from dataclasses import asdict
from hearth.core import Agent, Command, World
from hearth.scenario import load_scenario


def main() -> None:
    parser = argparse.ArgumentParser(description='Run or inspect the headless prototype')
    parser.add_argument('--operation', choices=('demo', 'capabilities', 'init', 'inspect', 'export', 'pause', 'resume', 'step', 'two-day', 'policy-init', 'policy-status', 'policy-step', 'policy-run'), default='demo')
    parser.add_argument('--scenario', help='version 1 JSON scenario file')
    parser.add_argument('--run', help='new or existing run ID')
    parser.add_argument('--minutes', type=int, help='game minutes for step')
    parser.add_argument('--step-index', type=int, help='expected durable policy step index')
    parser.add_argument('--step-id', help='stable idempotency key for step')
    parser.add_argument('--expected-revision', type=int, help='observed revision for step')
    args = parser.parse_args()
    if args.operation == 'capabilities':
        from hearth.capabilities import CAPABILITIES
        result = [asdict(item) for item in CAPABILITIES.values()]
    elif args.operation == 'demo':
        world = load_scenario(args.scenario).world if args.scenario else World(
            Agent('tessa', 'home', 1, hunger=1), {'home': ('field',), 'field': ('home',)})
        world.set_paused(False)
        world.advance(60)
        destinations = world.locations[world.agent.location]
        if not destinations:
            parser.error('demonstration requires an adjacent destination')
        receipt = world.execute(Command('demo-move', world.agent.id, world.revision, 'move', destinations[0]))
        result = {'agent': asdict(world.agent), 'minute': world.minute,
                  'receipt': asdict(receipt), 'events': world.events}
    else:
        from hearth.postgres import PostgresStore
        from hearth.two_day import run_two_days
        from hearth.policy import DurablePolicy
        dsn = os.environ.get('HEARTH_DSN')
        if not dsn or not args.run:
            parser.error('HEARTH_DSN and --run are required for database operations')
        store = PostgresStore(dsn)
        if args.operation in ('init', 'two-day', 'policy-init'):
            if not args.scenario:
                parser.error('--scenario is required for init, two-day and policy-init')
            scenario = load_scenario(args.scenario)
            store.migrate()
            if args.operation == 'init':
                store.create_scenario_run(args.run, scenario)
                result = store.inspect(args.run)
            elif args.operation == 'policy-init':
                DurablePolicy(store).create(args.run, scenario)
                result = DurablePolicy(store).status(args.run)
            else:
                result = run_two_days(store, args.run, scenario)
        elif args.operation == 'policy-status':
            result = DurablePolicy(store).status(args.run)
        elif args.operation == 'policy-step':
            if args.step_index is None:
                parser.error('--step-index is required for policy-step')
            result = DurablePolicy(store).step(args.run, args.step_index)
        elif args.operation == 'policy-run':
            result = DurablePolicy(store).run(args.run)
        elif args.operation == 'inspect':
            result = store.inspect(args.run)
        elif args.operation == 'export':
            result = store.export_run(args.run)
        elif args.operation in ('pause', 'resume'):
            store.set_paused(args.run, args.operation == 'pause')
            result = store.inspect(args.run)
        else:
            if args.minutes is None or not args.step_id or args.expected_revision is None:
                parser.error('--minutes, --step-id and --expected-revision are required for step')
            result = store.advance_once(args.run, args.step_id, args.expected_revision, args.minutes)
    print(json.dumps(result, sort_keys=True))

if __name__ == '__main__':
    main()
