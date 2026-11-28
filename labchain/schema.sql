PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS samples (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    lower_c REAL NOT NULL,
    upper_c REAL NOT NULL CHECK(upper_c >= lower_c),
    collected_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS handoffs (
    sequence INTEGER PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    sample_id TEXT NOT NULL REFERENCES samples(id),
    state TEXT NOT NULL CHECK(state IN ('collected','received','processed')),
    actor TEXT NOT NULL,
    location TEXT NOT NULL,
    occurred_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_handoffs_sample ON handoffs(sample_id, sequence DESC);
CREATE TABLE IF NOT EXISTS readings (
    reading_id TEXT PRIMARY KEY,
    sample_id TEXT NOT NULL REFERENCES samples(id),
    recorded_at TEXT NOT NULL,
    temperature_c REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_readings_sample_time ON readings(sample_id, recorded_at);
CREATE TRIGGER IF NOT EXISTS handoffs_no_update BEFORE UPDATE ON handoffs
BEGIN SELECT RAISE(ABORT, 'handoffs are append-only'); END;
CREATE TRIGGER IF NOT EXISTS handoffs_no_delete BEFORE DELETE ON handoffs
BEGIN SELECT RAISE(ABORT, 'handoffs are append-only'); END;
CREATE TRIGGER IF NOT EXISTS readings_no_update BEFORE UPDATE ON readings
BEGIN SELECT RAISE(ABORT, 'readings are immutable'); END;
CREATE TRIGGER IF NOT EXISTS readings_no_delete BEFORE DELETE ON readings
BEGIN SELECT RAISE(ABORT, 'readings are immutable'); END;
CREATE TRIGGER IF NOT EXISTS samples_no_update BEFORE UPDATE ON samples
BEGIN SELECT RAISE(ABORT, 'sample definitions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS samples_no_delete BEFORE DELETE ON samples
BEGIN SELECT RAISE(ABORT, 'sample definitions are immutable'); END;
