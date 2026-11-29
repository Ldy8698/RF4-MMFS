# Local MOD friction A/B MVP
Status: done

## Problem
Add an opt-in personal local simulation branch without changing upstream default wear or pretending client fatigue authority.
## Solution
Use current held rod, the same Pending fish and persisted equipped reel; estimate slip using upstream pull/drag deadband, server receipt time, and explicitly modelled heat. Port MF smoothstep/ramp A=2/B=3.5 and abstract wear; convert only additional washer wear through a versioned configurable conversion and existing transactional wear stream. Never apply a second permanent strength decay.
## User Stories
Enable explicitly in isolated local config; observe bounded status via existing chat protocol; stop/identity changes immediately revoke gains; disable restores unchanged upstream calculations. MF remains an independent client host.
## Implementation Decisions
No migration, new command, network framework, Frida, or native writes. Raw 14/8 load remains undecoded. LOCAL_MOD_SERVER signals are model-derived, never NATIVE_CLIENT verification. Fatigue requested multiplier is diagnostic only; applied multiplier remains 1. No lock C eligibility. Session/rod/fish/reel/cast-generation boundaries reset pressure. Missing/late ticks do not backfill eligibility.
## Testing Decisions
Baseline build/start; full test/vet/build gates; continuous-slip math, stale/invalid sources, off equivalence, session/rod/terminal invalidation, production 14/8 persistence and replay idempotency, existing strength/random-weight regression; local protocol push validation. No RF4 client proof claimed.
## Out of Scope
Actual client S/F effects, instantaneous native tension, thermal replication, lock B/C buffs, old save import, online accounts.
