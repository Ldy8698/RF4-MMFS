# Final native extra wear in the isolated R2.1 runtime

Status: in-progress

## Requirements

- Final wear is explicitly enabled in a separate R2 runtime and cannot run with the legacy candidate cost. The lock and washer rules can be disabled independently.
- Authenticated WEAR v5 events may have a paired native thermal revision and temperature. The legacy endpoint retains its prior contract. Require valid adjacent snapshots with live equipment identity and an advancing thermal input revision for washer costs.
- The isolated base washer calibration normalizes the observed rate by the configured composite reference oil factor. Existing slip qualification and relative oil protection apply. A factor of 1 restores the original absolute rate.
- Main-drive cost requires verified native benefit, valid lock/load, and continuous active equipment identity. Base wear continues through the existing mechanical ledger.
- Debit the bound component inside the existing WEAR-01 batch transaction. Keep idempotency, recovery, versioned 4/22 and reconnect snapshots.
- Windows tests cover the authenticated feed, component isolation, ordinary wear, gated accrual, duplicate rejection, 4/22 comparison and reopen. Mark in-game acceptance only after RF4 equipment panel and relog evidence.