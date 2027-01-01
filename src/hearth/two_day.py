"""Explicit, fixed two-day acceptance policy; this is not an LLM agent."""
from hearth.core import Command
from hearth.postgres import PostgresStore
from hearth.scenario import Scenario
from hearth.work import WorkRequest


def run_two_days(store: PostgresStore, run_id: str, scenario: Scenario) -> dict:
    home = scenario.world.agent.location
    site = scenario.work_site
    if site not in scenario.world.locations[home] or home not in scenario.world.locations[site]:
        raise ValueError('two-day policy needs a round-trip work site')
    if scenario.work_supply < 2 * scenario.work_yield:
        raise ValueError('two-day policy needs sufficient finite supply')
    store.create_scenario_run(run_id, scenario)
    store.set_paused(run_id, False)

    def command(key: str, capability: str, target: str = '') -> None:
        current = store.inspect(run_id)
        receipt = store.execute(run_id, Command(key, scenario.identity.id, current['revision'], capability, target))
        if receipt.status != 'succeeded':
            raise RuntimeError(f'policy action {key} rejected: {receipt.reason}')

    for day in (1, 2):
        command(f'day-{day}-out', 'move', site)
        revision = store.inspect(run_id)['revision']
        job = WorkRequest(f'day-{day}-work', scenario.identity.id, revision,
                          scenario.work_duration, scenario.work_yield)
        receipt = store.start_work(run_id, job)
        if receipt.status != 'pending':
            raise RuntimeError(f'work rejected: {receipt.reason}')
        result = store.advance_once(run_id, f'day-{day}-work-clock', store.inspect(run_id)['revision'], scenario.work_duration)
        if result['status'] != 'succeeded':
            raise RuntimeError(f"clock step rejected: {result['reason']}")
        if store.work_receipt(run_id, job.id).status != 'completed':
            raise RuntimeError('work did not complete')
        command(f'day-{day}-eat', 'consume')
        command(f'day-{day}-rest', 'rest')
        command(f'day-{day}-home', 'move', home)
        remaining = 1440 - scenario.work_duration
        if remaining:
            result = store.advance_once(run_id, f'day-{day}-idle-clock', store.inspect(run_id)['revision'], remaining)
            if result['status'] != 'succeeded':
                raise RuntimeError(f"clock step rejected: {result['reason']}")
    store.set_paused(run_id, True)
    return store.export_run(run_id)
