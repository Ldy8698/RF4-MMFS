# LOCAL MOD Server: friction A/B (v1)

Opt-in personal local simulation. Upstream v0.1.10 commit b447b896f06b9dcc6b24e24540cc9a9e82cd6760 is the fixed base; defaults preserve upstream behavior.

## Enable and authority

Under game.friction_mod set enabled: true; optionally feedback: true. Config is immutable for this server lifetime; restart with enabled: false to disable. Never point this branch at an existing personal save. See the isolated workspace example outside the repository. No migrations, new dependencies, gateway authentication changes, hosts edits, client Hooks or native writes are added.

The session and held rod resolve the same Pending fish (its GearGUID must explicitly match the rod; missing/conflicting references revoke gains) and the currently equipped, owned reel. Each enabled 14/8 sample refreshes the equipment cache. The slip rule is the upstream comparison of model-derived fish pull kgf versus effective drag kgf times the upstream deadband (default 1.05). The load proxy is clamp(model pull / rated washer drag,0,1), NOT measured instantaneous tension. Heat is a modelled slip-duty scalar, NOT Reel native T/h. 14/8 load telemetry is still undecoded; this mod does not pretend otherwise.

First sample only establishes a boundary. Receipt gaps outside (0,5] seconds revoke continuous pressure instead of backfilling the wait. Microsteps are at most one second. Heat rises by heat_rise_per_sec * model_load01 during simulated slip, otherwise falls by heat_decay_per_sec. Config defaults .08/s and .03/s are candidate local balance values.

A requires raw gear >= high_gear (default24) and <=28, model slip, heat>=.35 and model load>=.30. B additionally requires heat>=.75, load>=.70 continuously for6 seconds. Reused M3-D/OF-1 equations: A cap2, B cap3.5; smoothstep q*q*(3-2*q), ramp12s, gain rise1.8/s and fall5/s. Break in eligibility cancels extra gain immediately, with cooling kept separate. Gear29 is outside this friction contract; no lock B/C or physical lock claim is made.

Abstract wear ports wear_base=.000005/s, load_power=2.2, stress rise=.05/s*load, decay=.02/s, stress alpha2 and A/B penalties1/1.8. Only the explicit washer_life_per_abstract conversion (default .1 life/abstract-unit, v1 candidate balance) maps it to ADDITIONAL washer life loss. Add it once to the original SlipWear ledger. Existing stream/final settlement, washer performance recalculation, 4/22 component push and idempotency remain the single persistence path. No second permanent strength reduction is applied; other part wear is not multiplied.

## Fatigue boundary

RequestedFatigue is only a calculated candidate. AppliedFatigue is always1. The upstream server sends initial fish parameters but this branch has no verified live protocol that updates the client's encoded S/F accumulator without reconstructing the fish. It does not change f5/f6, resend fish models or claim shorter fights. Existing 24/27 chat explicitly says the fatigue candidate is NOT applied. Actual RF4 UI/behavior acceptance remains pending.

## Reusable state contract

FrictionModStatus JSON version1 has authority=LOCAL_MOD_SERVER and source=SERVER_PULL_DRAG_MODEL, FishGUID/RodGUID/ReelGUID, generation, mode, reason, slip_phase, slip_seconds, heat_proxy, model_load01, requested/applied fatigue, additional washer-life fraction and server sample/expiry Unix-ms. It is in-memory state, emitted under existing per-session structured logs. UID/SID belong to the session logging envelope, not a detached status object. Consumers must preserve that envelope and sample expiry; a cached mode is never permanent authorization. No new network service is introduced. MF remains an independent framework; consuming this optional contract is a future adapter, not a required MF dependency. Never relabel this state NATIVE_CLIENT.

State is reset on session identity/reconnect, rod/fish/reel/cast generation changes, drag setting update, fight terminal/break, missing or destroyed equipment, nonfinite input or stale source. Close revokes only states owned by that Session, not another concurrent account/session. No updates means expiry; the next observation cannot inherit old charged time.

## Feedback and tests

feedback reuses buildChatEchoPush and Session.Push(24,27); normal 4/22 wear trees are reused. No command/args shape changed. tools/proto.ps1 cannot list this push-only command; command_contract.json and the existing stamina/chat production helper provide the contract, enforced by Push and exercised over the local framed tunnel.

New tests: TestMODFriction* (math/bounds, production14/8 -> SQLite wear and replay, lifecycle, actual local tunnel records and 24/27 plus4/22 output, exact off accounting), TestFrictionModConfig. The end-to-end harness uses owned sessions and controlled receipt boundaries, not a real RF4 client or measured physical slip.

## Upgrade

Keep this local branch separate. Pin a new stable upstream in a NEW workspace, replay this small patch set, review the recordFightReelLoad/claim/flush/session/rod seams, rerun the full gates and the mod tests. Do not merge saves or apply this branch's runtime directory to an old personal installation. No upstream push/PR/tag is performed.
