PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    file_name TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    processed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recordings (
    recording_id TEXT PRIMARY KEY,
    site_id TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    uploaded_at TEXT NOT NULL,
    duration_s REAL NOT NULL CHECK(duration_s > 0),
    fps REAL NOT NULL CHECK(fps > 0),
    dropped_fraction REAL NOT NULL CHECK(dropped_fraction BETWEEN 0 AND 1),
    content_sha256 TEXT NOT NULL UNIQUE,
    fingerprint TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('accepted','review')),
    issues_json TEXT NOT NULL,
    first_run_id INTEGER NOT NULL REFERENCES runs(id)
);
CREATE INDEX IF NOT EXISTS ix_recordings_site_status ON recordings(site_id, status);
CREATE TABLE IF NOT EXISTS row_results (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    line_number INTEGER NOT NULL,
    recording_id TEXT,
    outcome TEXT NOT NULL CHECK(outcome IN ('accepted','review','duplicate','rejected')),
    reasons_json TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    UNIQUE(run_id,line_number)
);
CREATE TRIGGER IF NOT EXISTS recording_no_update BEFORE UPDATE ON recordings
BEGIN SELECT RAISE(ABORT, 'recordings are immutable; conflicting retries must be reviewed'); END;
CREATE TRIGGER IF NOT EXISTS recording_no_delete BEFORE DELETE ON recordings
BEGIN SELECT RAISE(ABORT, 'recordings are immutable'); END;
