PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS sites (
    id TEXT PRIMARY KEY CHECK(length(trim(id)) > 0),
    name TEXT NOT NULL CHECK(length(trim(name)) > 0)
);
CREATE TABLE IF NOT EXISTS equipment (
    id TEXT PRIMARY KEY CHECK(length(trim(id)) > 0),
    label TEXT NOT NULL CHECK(length(trim(label)) > 0),
    maintenance INTEGER NOT NULL DEFAULT 0 CHECK(maintenance IN (0,1))
);
CREATE TABLE IF NOT EXISTS deployments (
    id TEXT PRIMARY KEY,
    site_id TEXT NOT NULL REFERENCES sites(id),
    equipment_id TEXT NOT NULL REFERENCES equipment(id),
    operator TEXT NOT NULL,
    start_at TEXT NOT NULL,
    end_at TEXT NOT NULL CHECK(end_at > start_at),
    status TEXT NOT NULL DEFAULT 'planned'
        CHECK(status IN ('planned','checked_out','returned','cancelled')),
    checkout_at TEXT,
    returned_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_deployments_equipment_window
    ON deployments(equipment_id, status, start_at, end_at);
CREATE TRIGGER IF NOT EXISTS prevent_overlap_insert
BEFORE INSERT ON deployments WHEN NEW.status IN ('planned','checked_out')
BEGIN
    SELECT RAISE(ABORT, 'equipment booking overlaps') WHERE EXISTS (
        SELECT 1 FROM deployments d
        WHERE d.equipment_id = NEW.equipment_id
          AND d.status IN ('planned','checked_out')
          AND NEW.start_at < d.end_at AND NEW.end_at > d.start_at
    );
END;
CREATE TRIGGER IF NOT EXISTS prevent_overlap_update
BEFORE UPDATE ON deployments WHEN NEW.status IN ('planned','checked_out')
BEGIN
    SELECT RAISE(ABORT, 'equipment booking overlaps') WHERE EXISTS (
        SELECT 1 FROM deployments d
        WHERE d.equipment_id = NEW.equipment_id AND d.id <> OLD.id
          AND d.status IN ('planned','checked_out')
          AND NEW.start_at < d.end_at AND NEW.end_at > d.start_at
    );
END;
CREATE UNIQUE INDEX IF NOT EXISTS ix_one_active_checkout
    ON deployments(equipment_id) WHERE status = 'checked_out';
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY,
    deployment_id TEXT NOT NULL REFERENCES deployments(id),
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_events
BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END;
