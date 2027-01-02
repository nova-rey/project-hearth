"""Non-durable headless command adapter for tests and local experiments."""
from copy import deepcopy
from dataclasses import asdict
from threading import RLock

from hearth.core import Command, Receipt, World, _text, validate_command

class InMemoryCommandAdapter:
    """Process-local mock; no crash, cross-process or live-game guarantees."""
    def __init__(self) -> None:
        self._runs: dict[str, World] = {}
        self._lock = RLock()

    def create_run(self, run_id: str, world: World) -> None:
        _text(run_id, 'run ID')
        if not isinstance(world, World):
            raise ValueError('invalid world')
        world.__post_init__()
        if world.revision != 0 or world.events or world.receipts:
            raise ValueError('run must be new')
        with self._lock:
            if run_id in self._runs:
                raise ValueError('run already exists')
            self._runs[run_id] = deepcopy(world)

    def execute(self, run_id: str, command: Command) -> Receipt:
        _text(run_id, 'run ID')
        validate_command(command)
        with self._lock:
            if run_id not in self._runs:
                raise KeyError('unknown run')
            return deepcopy(self._runs[run_id].execute(command))

    def inspect(self, run_id: str) -> dict:
        """Operator-only snapshot, deliberately outside the command port."""
        _text(run_id, 'run ID')
        with self._lock:
            if run_id not in self._runs:
                raise KeyError('unknown run')
            world = self._runs[run_id]
            return {'state': {'agent': asdict(world.agent),
                              'locations': {name: list(edges) for name, edges in world.locations.items()},
                              'minute': world.minute, 'paused': world.paused,
                              'needs_interval': world.needs_interval},
                    'revision': world.revision}
