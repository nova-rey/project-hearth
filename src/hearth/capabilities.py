"""Versioned headless capability catalog; no game or model provider types."""
from dataclasses import dataclass
from types import MappingProxyType

@dataclass(frozen=True)
class Capability:
    name: str
    version: int
    executor: str
    description: str

CAPABILITIES = MappingProxyType({
    'move': Capability('move', 1, 'command', 'Move to an adjacent known location.'),
    'consume': Capability('consume', 1, 'command', 'Consume one available food unit.'),
    'rest': Capability('rest', 1, 'command', 'Reduce fatigue by one unit when possible.'),
    'wait': Capability('wait', 1, 'clock_step', 'Advance game time with an idempotent clock step.'),
    'perform_work': Capability('perform_work', 1, 'work_job', 'Reserve finite site supply for timed work.'),
})


def resolve_capability(name: str, version: int, executor: str) -> Capability | None:
    """Return a definition only for the exact implemented version and boundary."""
    if type(name) is not str or type(version) is not int or type(executor) is not str:
        return None
    capability = CAPABILITIES.get(name)
    if capability is None or capability.version != version or capability.executor != executor:
        return None
    return capability
