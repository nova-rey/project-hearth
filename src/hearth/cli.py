"""Small CPU-only demonstration, with no model or game."""
import json
from dataclasses import asdict
from hearth.core import Agent, Command, World

def main() -> None:
    world = World(Agent("tessa", "home", 1, hunger=1), {"home": ("field",), "field": ("home",)})
    world.set_paused(False)
    world.advance(60)
    receipt = world.execute(Command("demo-move", "tessa", world.revision, "move", "field"))
    print(json.dumps({"agent": asdict(world.agent), "minute": world.minute,
                      "receipt": asdict(receipt), "events": world.events}, sort_keys=True))

if __name__ == "__main__":
    main()
