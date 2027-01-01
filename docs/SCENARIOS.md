# Initial headless scenario

`scenarios/single_agent.json` is a version-1 fixture for the in-memory adapter. Load it with `PYTHONPATH=src python3 -m hearth.cli --scenario scenarios/single_agent.json`. The demo unpauses, advances the clock by one hour, and moves the actor to the first adjacent location. It is scripted, not an autonomous plan.

The loader requires exact keys, unique JSON object keys, a nonnegative integer seed and time, a boolean pause flag, a bounded nonnegative food/needs count, valid directed adjacency and a valid initial location. Stable UUIDv5 derives from the scenario ID, seed and authored agent key; it identifies the same original logical actor when the same fixture is replayed. A run/timeline must still scope this identity in any persistence or agent access API. Names and biography are authored data, not rights or capabilities.

Only one actor and this small fixed schema are currently supported. Currency, item registry, skills, goals, capabilities, multiple agents, and a persisted scenario/version association remain future work. This fixture alone does not satisfy the M1 two-day policy or privacy gate.
