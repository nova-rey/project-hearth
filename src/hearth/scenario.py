"""Strict, versioned scenario input for the single-actor headless slice."""
from dataclasses import dataclass
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from hearth.core import Agent, MAX_AMOUNT, World

@dataclass(frozen=True)
class Identity:
    id: str
    key: str
    name: str
    biography: str

@dataclass(frozen=True)
class Scenario:
    version: int
    canonical_json: str
    scenario_id: str
    seed: int
    work_site: str | None
    work_supply: int
    work_yield: int
    work_duration: int
    identity: Identity
    world: World


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def _keys(value, expected, label):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise ValueError(f'invalid {label} fields')


def _text(value, label):
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError(f'invalid {label}')
    return value


def _integer(value, label, maximum=MAX_AMOUNT):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(f'invalid {label}')
    return value


def load_scenario(path: str | Path) -> Scenario:
    with Path(path).open(encoding='utf-8') as source:
        data = json.load(source, object_pairs_hook=_object)
    return parse_scenario(data)


def parse_scenario(data: dict) -> Scenario:
    required_fields = {'version', 'scenario_id', 'seed', 'clock', 'locations', 'agent'}
    if not isinstance(data, dict) or type(data.get('version')) is not int or data['version'] not in (1, 2):
        raise ValueError('unsupported scenario version')
    version = data['version']
    allowed = (required_fields, required_fields | {'rules'}) if version == 1 else (required_fields | {'rules'},)
    if set(data) not in allowed:
        raise ValueError('invalid scenario fields')
    scenario_id = _text(data['scenario_id'], 'scenario ID')
    seed = _integer(data['seed'], 'seed', 2**63 - 1)
    clock = data['clock']
    _keys(clock, ('minute', 'paused'), 'clock')
    minute = _integer(clock['minute'], 'minute', 2**63 - 1)
    if type(clock['paused']) is not bool:
        raise ValueError('invalid paused flag')
    locations = data['locations']
    if not isinstance(locations, dict) or not locations:
        raise ValueError('locations required')
    for key, edges in locations.items():
        _text(key, 'location')
        if not isinstance(edges, list) or any(not isinstance(edge, str) or edge not in locations for edge in edges):
            raise ValueError('invalid location adjacency')
        if len(set(edges)) != len(edges):
            raise ValueError('duplicate adjacency')
    needs_interval = None
    work_site = None
    work_supply = work_yield = work_duration = 0
    if 'rules' in data:
        rules = data['rules']
        _keys(rules, ('needs_interval', 'work_site', 'work_supply', 'work_yield', 'work_duration'), 'rules')
        needs_interval = _integer(rules['needs_interval'], 'needs interval', 2**63 - 1)
        if not needs_interval:
            raise ValueError('invalid needs interval')
        work_site = _text(rules['work_site'], 'work site')
        if work_site not in locations:
            raise ValueError('unknown work site')
        work_supply = _integer(rules['work_supply'], 'work supply')
        work_yield = _integer(rules['work_yield'], 'work yield')
        work_duration = _integer(rules['work_duration'], 'work duration', 1440)
        if not work_yield or not work_duration:
            raise ValueError('invalid work rule')
    agent = data['agent']
    required = {'key', 'name', 'biography', 'location', 'food', 'hunger', 'fatigue'}
    if not isinstance(agent, dict) or set(agent) not in (required, required | {'currency'}):
        raise ValueError('invalid agent fields')
    key = _text(agent['key'], 'agent key')
    name = _text(agent['name'], 'agent name')
    biography = _text(agent['biography'], 'biography')
    location = _text(agent['location'], 'agent location')
    food = _integer(agent['food'], 'food')
    hunger = _integer(agent['hunger'], 'hunger')
    fatigue = _integer(agent['fatigue'], 'fatigue')
    currency = _integer(agent.get('currency', 0), 'currency')
    # JSON encoding avoids ambiguities when IDs contain separators.
    identity_name = json.dumps([scenario_id, seed, key], ensure_ascii=True, separators=(',', ':'))
    identity = Identity(str(uuid5(NAMESPACE_URL, 'project-hearth:' + identity_name)), key, name, biography)
    world = World(Agent(identity.id, location, food, hunger, fatigue, currency),
                  {key: tuple(edges) for key, edges in locations.items()}, minute=minute, paused=clock['paused'], needs_interval=needs_interval)
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(',', ':'))
    return Scenario(version, canonical, scenario_id, seed, work_site, work_supply, work_yield, work_duration, identity, world)
