# Project Hearth

A research platform for persistent, independent agents in a rule-governed world, with Skyrim as a future replaceable embodiment. This repository currently contains a **small in-memory headless prototype**, not a society, model integration, or Skyrim adapter. See [review](docs/REVIEW.md), [plan](docs/IMPLEMENTATION_PLAN.md), and [progress](docs/PROGRESS.md).

## CPU-only prototype

Requires Python 3.12; no runtime dependencies, game, GPU, database or network.

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m hearth.cli
```

The demonstration runs a fixed command, not an autonomous agent. Process restart loses all state. The prototype's in-memory receipts do not prove durability, concurrency safety, transactional isolation, scheduler behavior, or a game effect. Do not use it for consequential state.
