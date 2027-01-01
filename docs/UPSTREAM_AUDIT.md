# Upstream reconnaissance

Checked 2027-01-01; documentation evidence only, no installed game or runtime, exact tag/hash or live proof. Do not treat a documentation claim as a verified adapter capability.

| Candidate | Evidence | Status / unresolved |
| --- | --- | --- |
| [SkyrimNet](https://github.com/FatelessAI/SkyrimNet-GamePlugin) | Project advertises Papyrus, C++ and MCP interfaces and says it is not open source. Its [license](https://github.com/FatelessAI/SkyrimNet-GamePlugin/blob/main/LICENSE) separately identifies the Papyrus API as MIT. | UNKNOWN: exact externally commanded action, actual success/failure receipt, actor mapping, disabling competing cognition and compatibility. Audit pinned release and terms before use. |
| [SeverActions](https://github.com/Severause/SeverActions) | Advertises an action framework with version-specific runtime and plugin requirements. | UNKNOWN: license/distribution boundaries, exact external invocation/receipts, tested game versions. |
| [CHIM](https://dwemerdynamics.com/chim/index.html) | Candidate described by brief. | UNKNOWN: current release, license, API, actor control, witness policy and action receipt. |
| [Mantella](https://github.com/art-from-the-machine/Mantella) | Repository advertises AGPL-3.0 and a speech/model pipeline. | UNKNOWN: exact integration boundaries, reusable APIs, dependency release compatibility; do not copy code without license review. |
| [PostgreSQL](https://www.postgresql.org/docs/current/transaction-iso.html) | Transaction behavior must be tested under chosen isolation and locking. | NOT IMPLEMENTED; version and migration approach unselected. |

Live proof plan: inventory user's authorized disposable profile and exact runtime; pin releases and licenses; bind one original actor, execute a constrained move, observe arrival/failure, test unloaded/disconnected and restart conditions, and establish whether state-changing effects can be reconciled. No proprietary assets or game saves in repository. Until evidence exists all actor/state/control/recovery capabilities are UNKNOWN, not PASS.
