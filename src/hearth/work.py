"""Typed request and receipt for one headless finite-source work action."""
from dataclasses import dataclass, field
from typing import Literal

@dataclass(frozen=True)
class WorkRequest:
    id: str
    actor: str
    expected_revision: int
    duration: int
    quantity: int
    version: int = 1

@dataclass(frozen=True)
class WorkReceipt:
    job_id: str
    status: Literal['rejected', 'pending', 'completed', 'cancelled']
    reason: str
    due_minute: int | None
    effects: dict = field(default_factory=dict)
