"""Small deterministic, in-memory domain prototype; no external effects."""
from dataclasses import asdict, dataclass, field
import json
from typing import Literal

MAX_AMOUNT = 1_000_000

@dataclass(frozen=True)
class Command:
    id: str
    actor: str
    expected_revision: int
    capability: str
    target: str = ""

@dataclass(frozen=True)
class Receipt:
    command_id: str
    status: Literal["succeeded", "rejected"]
    reason: str
    revision: int

@dataclass
class Agent:
    id: str
    location: str
    food: int
    hunger: int = 0
    fatigue: int = 0

@dataclass
class World:
    agent: Agent
    locations: dict[str, tuple[str, ...]]
    minute: int = 0
    paused: bool = True
    revision: int = 0
    receipts: dict[str, tuple[Command, Receipt]] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.agent.id or self.agent.location not in self.locations:
            raise ValueError("invalid actor or initial location")
        if type(self.agent.food) is not int or not 0 <= self.agent.food <= MAX_AMOUNT:
            raise ValueError("invalid initial food")
        if any(target not in self.locations for edges in self.locations.values() for target in edges):
            raise ValueError("unknown adjacent location")
        if type(self.minute) is not int or self.minute < 0:
            raise ValueError("invalid time")

    def set_paused(self, paused: bool) -> None:
        if type(paused) is not bool:
            raise ValueError("paused must be boolean")
        if self.paused != paused:
            self.paused = paused
            self.revision += 1
            self.events.append({"type": "clock_paused" if paused else "clock_resumed",
                                "minute": self.minute, "revision": self.revision})

    def advance(self, minutes: int) -> None:
        if type(minutes) is not int or not 0 < minutes <= 1440:
            raise ValueError("minutes must be an integer between 1 and 1440")
        if self.paused:
            raise ValueError("clock is paused")
        self.minute += minutes
        self.revision += 1
        self.events.append({"type": "clock_advanced", "minute": self.minute, "revision": self.revision})

    def execute(self, command: Command) -> Receipt:
        if not isinstance(command.id, str) or not command.id:
            raise ValueError("command ID required")
        prior = self.receipts.get(command.id)
        if prior:
            if json.dumps(asdict(prior[0]), sort_keys=True) != json.dumps(asdict(command), sort_keys=True):
                raise ValueError("command ID reused with different payload")
            return prior[1]
        reason = ""
        if command.actor != self.agent.id:
            reason = "unknown actor"
        elif type(command.expected_revision) is not int or command.expected_revision != self.revision:
            reason = "stale revision"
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
        if not reason:
            self.revision += 1
            self.events.append({"type": command.capability, "command_id": command.id,
                                "minute": self.minute, "revision": self.revision})
        receipt = Receipt(command.id, "rejected" if reason else "succeeded", reason, self.revision)
        self.receipts[command.id] = (command, receipt)
        return receipt
