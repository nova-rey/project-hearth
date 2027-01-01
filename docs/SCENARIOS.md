# Initial headless scenario

`scenarios/single_agent.json` is a version-1 fixture for the headless adapter. Load it with `PYTHONPATH=src python3 -m hearth.cli --scenario scenarios/single_agent.json`. The demo unpauses, advances the clock by one hour, and moves the actor to the first adjacent location. It is scripted, not an autonomous plan.

The loader requires exact keys, unique JSON object keys, a nonnegative integer seed and time, a boolean pause flag, a bounded nonnegative food/needs count, valid directed adjacency a valid initial location, an explicit finite work site and supply, a work duration/yield, and a positive game-time needs interval. Stable UUIDv5 derives from the scenario ID, seed and authored agent key; it identifies the same original logical actor when the same fixture is replayed. A run/timeline must still scope this identity in any persistence or agent access API. Names and biography are authored data, not rights or capabilities.

Only one actor and this small fixed schema are currently supported. The PostgreSQL integration branch persists the canonical snapshot, version, seed and checksum per run. Currency, item registry, skills, goals, capabilities and multiple agents remain future work. This fixture alone does not satisfy the M1 two-day policy or privacy gate.

The two-day fixture is a fixed policy: travel to the authored site, reserve supply, wait for committed work, consume, rest, return home and advance to the next day. Needs increase by one unit per configured interval of simulated time; this is an experimental rule, not a physiological claim. Finite site supply is converted to food only through completed work; consumption is an explicit sink.
