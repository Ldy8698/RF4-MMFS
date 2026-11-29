# Main-drive local MOD wear
Status: done

## Problem
The accepted friction MVP only charges additional washer wear.
## Solution
Default-off main_drive_enabled and independent main_drive_life_per_abstract convert the same A/B abstract wear to gear-life loss. Carry a separate ledger into the existing reel transaction and component-tree feedback. No second strength decay or client S/F writes.
## User Stories
Enable gear wear explicitly; disable preserves MVP; interruption resets qualification; final settlement is not repeated.
## Implementation Decisions
Separate worktree/saves/binaries; no migration or protocol shape changes. Main gear category only, no washer duplication. Reset gear ledger during stream flush. Reuse existing performance recalculation once.
## Testing Decisions
A/B calculations, flags, invalid config, actual database gear vs washer deltas, stream/final idempotency, lifecycle revocation and decoded local protocol gear durability. Build/vet/full Go tests.
## Out of Scope
Native fatigue, RF4 Attach, Gateway deployment, personal databases and MF changes.
