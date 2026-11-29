CREATE TABLE IF NOT EXISTS fight_wear_batches (
    id TEXT PRIMARY KEY,
    uid INTEGER NOT NULL,
    payload TEXT NOT NULL,
    status INTEGER NOT NULL DEFAULT 0 CHECK(status IN (0,1,2,3))
);
CREATE INDEX IF NOT EXISTS idx_fight_wear_status ON fight_wear_batches(status);
