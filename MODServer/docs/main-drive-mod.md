# Local MOD main-drive A/B wear

Independent extension of the accepted local friction MVP. No native-client authority is claimed.

## Configuration and math

Both game.friction_mod.enabled and main_drive_enabled must be true. main_drive_enabled defaults false; omitting it preserves the accepted MVP. main_drive_life_per_abstract defaults .05, finite in (0,1], units gear-life fraction per abstract wear unit, a v1 local balance conversion. Zero chooses the documented default, not disable; use the explicit flag.

Reuse the same A/B qualification, durations, smoothstep gain, abstract stress wear and cooling. Calculate main-drive life directly from ABSTRACT wear using its own conversion, never from washer wear. Washer conversion remains independent. Disqualification, stopped slip, stale input, session/rod/reel/fish/cast-generation changes immediately cancel additional eligibility as before. S/F remains unmodified (AppliedFatigue=1).

## Settlement

A separate in-memory modExtraMainDrive ledger carries the dose through partCounts.MainDriveLife. Only reelPartCatGear receives it, once, added to the original category-specific life wear. It is not extra stress time and does not multiply oil, bearing, spool, rod or washer wear. Missing gear is not synthesized and does not incur a fictitious component deduction.

Stream flush clears the gear dose along with the existing claimed ledger. Final settlement uses the original claim/idempotency rules. Existing item-tree transaction, reel body aggregation, canonical strength and ReelPerformance update run in their original path. No second strength-decay formula or SQL write channel is added. Durability feedback uses the same 4/22 component-tree protocol; JSON diagnostics additionally expose extra_main_drive_life as a requested ledger amount, not proof of database commit.

## Validation and rollback

Tests separately compare actual gear loss to original gear wear plus the new dose, and washer loss to its independent original/MVP ledger. They check default/off flags, malformed conversion, terminal replay, SQLite rollback, streaming, session/rod/reel/fish revocation and real framed local protocol decoding for the target gear GUID. Receipt times and fish are controlled fixtures, not RF4 client gameplay evidence.

This lives in a separate workspace and SQLite directory. Stop this executable with Ctrl+C; restore your previous local MVP launch/config (unmodified), or disable main_drive_enabled and restart this server to stop future extra gear wear. Already committed wear is not magically repaired. Do not copy test databases into personal saves. Gateway routing, RF4 launch and S/F implementation are excluded.
