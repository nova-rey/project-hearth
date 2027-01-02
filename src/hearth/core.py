"""Small deterministic, in-memory domain prototype; no external effects."""
from dataclasses import asdict, dataclass, field
import json
from typing import Literal

from hearth.capabilities import resolve_capability

MAX_AMOUNT = 1_000_000
MAX_CLOCK = 2**63 - 1


def _text(value: object, label: str, *, empty: bool = False) -> None:
    if type(value) is not str or (not empty and not value.strip()) or len(value) > 256:
        raise ValueError(f'invalid {label}')


def validate_command(command: 'Command') -> None:
    if not isinstance(command, Command):
        raise ValueError('invalid command')
    _text(command.id, 'command ID')
    _text(command.actor, 'actor')
    _text(command.capability, 'capability')
    _text(command.target, 'target', empty=True)
    if type(command.expected_revision) is not int or not 0 <= command.expected_revision <= MAX_CLOCK:
        raise ValueError('invalid revision')
    if type(command.version) is not int or not 1 <= command.version <= MAX_CLOCK:
        raise ValueError('invalid capability version')

@dataclass(frozen=True)
class Command:
    id: str
    actor: str
    expected_revision: int
    capability: str
    target: str = ""
    version: int = 1

@dataclass(frozen=True)
class Receipt:
    command_id: str
    status: Literal["succeeded", "rejected"]
    reason: str
    revision: int
    effects: dict = field(default_factory=dict)

@dataclass
class Agent:
    id: str
    location: str
    food: int
    hunger: int = 0
    fatigue: int = 0
    currency: int = 0

@dataclass
class World:
    agent: Agent
    locations: dict[str, tuple[str, ...]]
    minute: int = 0
    paused: bool = True
    revision: int = 0
    needs_interval: int | None = None
    receipts: dict[str, tuple[Command, Receipt]] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not isinstance(self.agent, Agent):
            raise ValueError('invalid agent')
        _text(self.agent.id, 'actor ID')
        _text(self.agent.location, 'location')
        if type(self.locations) is not dict or not self.locations:
            raise ValueError('invalid locations')
        for location, edges in self.locations.items():
            _text(location, 'location')
            if type(edges) is not tuple:
                raise ValueError('invalid adjacency')
            for target in edges:
                _text(target, 'adjacent location')
                if target not in self.locations:
                    raise ValueError('unknown adjacent location')
            if len(set(edges)) != len(edges):
                raise ValueError('duplicate adjacent location')
        if self.agent.location not in self.locations:
            raise ValueError('invalid initial location')
        for value in (self.agent.food, self.agent.hunger, self.agent.fatigue, self.agent.currency):
            if type(value) is not int or not 0 <= value <= MAX_AMOUNT:
                raise ValueError('invalid resources or needs')
        if type(self.minute) is not int or not 0 <= self.minute <= MAX_CLOCK:
            raise ValueError('invalid time')
        if type(self.revision) is not int or not 0 <= self.revision <= MAX_CLOCK:
            raise ValueError('invalid revision')
        if type(self.paused) is not bool:
            raise ValueError('invalid pause flag')
        if self.needs_interval is not None and (type(self.needs_interval) is not int or not 1 <= self.needs_interval <= MAX_CLOCK):
            raise ValueError('invalid needs interval')

    def _revision_available(self) -> None:
        if self.revision >= MAX_CLOCK:
            raise ValueError('revision overflow')

    def set_paused(self, paused: bool) -> None:
        if type(paused) is not bool:
            raise ValueError("paused must be boolean")
        if self.paused != paused:
            self._revision_available()
            self.paused = paused
            self.revision += 1
            self.events.append({"type": "clock_paused" if paused else "clock_resumed",
                                "minute": self.minute, "revision": self.revision})

    def advance(self, minutes: int) -> None:
        if type(minutes) is not int or not 0 < minutes <= 1440:
            raise ValueError("minutes must be an integer between 1 and 1440")
        if self.paused:
            raise ValueError("clock is paused")
        if self.minute + minutes > MAX_CLOCK:
            raise ValueError('clock overflow')
        self._revision_available()
        old_minute = self.minute
        self.minute += minutes
        # Needs are evaluated at scenario-configured game-time boundaries.
        intervals = 0 if self.needs_interval is None else self.minute // self.needs_interval - old_minute // self.needs_interval
        old_hunger, old_fatigue = self.agent.hunger, self.agent.fatigue
        self.agent.hunger = min(MAX_AMOUNT, self.agent.hunger + intervals)
        self.agent.fatigue = min(MAX_AMOUNT, self.agent.fatigue + intervals)
        self.revision += 1
        self.events.append({"type": "clock_advanced", "minute": self.minute,
                            "revision": self.revision,
                            "hunger_delta": self.agent.hunger - old_hunger,
                            "fatigue_delta": self.agent.fatigue - old_fatigue})

    def execute(self, command: Command) -> Receipt:
        validate_command(command)
        prior = self.receipts.get(command.id)
        if prior:
            if json.dumps(asdict(prior[0]), sort_keys=True) != json.dumps(asdict(command), sort_keys=True):
                raise ValueError("command ID reused with different payload")
            return prior[1]
        self._revision_available()
        before = asdict(self.agent)
        reason = ""
        if command.actor != self.agent.id:
            reason = "unknown actor"
        elif type(command.expected_revision) is not int or command.expected_revision != self.revision:
            reason = "stale revision"
        elif resolve_capability(command.capability, command.version, 'command') is None:
            reason = 'unsupported capability or version'
        elif command.capability == "move":
            if command.target not in self.locations[self.agent.location]:
                reason = "unreachable destination"
            else:
                self.agent.location = command.target
        elif command.capability == "consume":
            if self.agent.food < 1:
                reason = "insufficient food"
            else:
                self.agent.food -= 1
                self.agent.hunger = max(0, self.agent.hunger - 1)
        elif command.capability == "rest":
            self.agent.fatigue = max(0, self.agent.fatigue - 1)
        else:
            reason = "unsupported capability"
        effects = {}
        if not reason:
            after = asdict(self.agent)
            effects = {key: {'before': before[key], 'after': after[key]}
                       for key in before if before[key] != after[key]}
            self.revision += 1
            self.events.append({"type": command.capability, "command_id": command.id,
                                "minute": self.minute, "revision": self.revision, "capability_version": command.version, "effects": effects})
        receipt = Receipt(command.id, "rejected" if reason else "succeeded", reason, self.revision, effects)
        self.receipts[command.id] = (command, receipt)
        return receipt
