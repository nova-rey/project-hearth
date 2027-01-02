"""Entry point for the versioned, fixed two-day acceptance policy."""
from hearth.policy import DurablePolicy
from hearth.postgres import PostgresStore
from hearth.scenario import Scenario


def run_two_days(store: PostgresStore, run_id: str, scenario: Scenario) -> dict:
    policy = DurablePolicy(store)
    policy.create(run_id, scenario)
    return policy.run(run_id)
