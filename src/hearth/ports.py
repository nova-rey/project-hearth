"""Repository-owned ports for the currently implemented headless slice."""
from typing import Protocol, runtime_checkable

from hearth.core import Command, Receipt

@runtime_checkable
class CommandExecutor(Protocol):
    """Execute a validated command in one run; not an agent data-access facade.

    The narrow port covers immediate commands only. Timed work, clocks, operator
    inspection, authentication and physical Skyrim receipts require other contracts.
    """
    def execute(self, run_id: str, command: Command) -> Receipt: ...
