"""Equipment reservations and handoffs. All database writes are local."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent

class DomainError(ValueError):
    """An operation violates a user-facing rule."""

def timestamp(value):
    """Store fixed-width UTC values so SQL string comparisons are chronological."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("timezone required")
        return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, AttributeError) as exc:
        raise DomainError("Use an ISO timestamp with a timezone, e.g. 2026-11-20T09:00:00Z") from exc

def required(value):
    if not isinstance(value, str) or not value.strip():
        raise DomainError("IDs, names and actors must not be blank")
    return value.strip()

class Ledger:
    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript((ROOT / "schema.sql").read_text())

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    def add_site(self, site_id, name):
        self.db.execute("INSERT INTO sites VALUES (?, ?)", (required(site_id), required(name)))

    def add_equipment(self, equipment_id, label):
        self.db.execute("INSERT INTO equipment(id, label) VALUES (?, ?)",
                        (required(equipment_id), required(label)))

    def maintenance(self, equipment_id, enabled):
        equipment_id = required(equipment_id)
        with self.transaction():
            if not self.db.execute("SELECT 1 FROM equipment WHERE id=?", (equipment_id,)).fetchone():
                raise DomainError("Unknown equipment")
            if enabled and self.db.execute(
                "SELECT 1 FROM deployments WHERE equipment_id=? AND status IN ('planned','checked_out')",
                (equipment_id,)).fetchone():
                raise DomainError("Cancel bookings and return equipment before maintenance")
            self.db.execute("UPDATE equipment SET maintenance=? WHERE id=?", (int(enabled), equipment_id))

    def reserve(self, deployment_id, site_id, equipment_id, operator, start, end, actor):
        values = [required(x) for x in (deployment_id, site_id, equipment_id, operator, actor)]
        deployment_id, site_id, equipment_id, operator, actor = values
        start, end = timestamp(start), timestamp(end)
        if start >= end:
            raise DomainError("End must be later than start")
        with self.transaction():
            eq = self.db.execute("SELECT * FROM equipment WHERE id=?", (equipment_id,)).fetchone()
            if eq is None or eq["maintenance"]:
                raise DomainError("Equipment is unknown or in maintenance")
            self.db.execute(
                "INSERT INTO deployments(id,site_id,equipment_id,operator,start_at,end_at) VALUES (?,?,?,?,?,?)",
                (deployment_id, site_id, equipment_id, operator, start, end))
            now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
            self.db.execute("INSERT INTO audit_events(deployment_id,action,actor,at) VALUES (?,?,?,?)",
                            (deployment_id, "reserved", actor, now))

    def transition(self, deployment_id, target, actor, at):
        actor, at = required(actor), timestamp(at)
        with self.transaction():
            row = self.db.execute("SELECT * FROM deployments WHERE id=?", (deployment_id,)).fetchone()
            if row is None:
                raise DomainError("Unknown deployment")
            valid = {"planned": {"checked_out", "cancelled"}, "checked_out": {"returned"}}
            if target not in valid.get(row["status"], set()):
                raise DomainError(f"Cannot change {row['status']} to {target}")
            if target == "checked_out":
                if not row["start_at"] <= at < row["end_at"]:
                    raise DomainError("Checkout must be inside the reserved window")
                if self.db.execute("SELECT maintenance FROM equipment WHERE id=?", (row["equipment_id"],)).fetchone()[0]:
                    raise DomainError("Equipment is in maintenance")
                self.db.execute("UPDATE deployments SET status=?, checkout_at=? WHERE id=?", (target, at, deployment_id))
            elif target == "returned":
                if at < row["checkout_at"]:
                    raise DomainError("Return cannot precede checkout")
                self.db.execute("UPDATE deployments SET status=?, returned_at=? WHERE id=?", (target, at, deployment_id))
            else:
                self.db.execute("UPDATE deployments SET status=? WHERE id=?", (target, deployment_id))
            self.db.execute("INSERT INTO audit_events(deployment_id,action,actor,at) VALUES (?,?,?,?)",
                            (deployment_id, target, actor, at))

    def summary(self, as_of):
        as_of = timestamp(as_of)
        rows = [dict(r) for r in self.db.execute(
            "SELECT d.*, s.name AS site, e.label AS equipment FROM deployments d "
            "JOIN sites s ON s.id=d.site_id JOIN equipment e ON e.id=d.equipment_id ORDER BY d.start_at,d.id")]
        return {"as_of": as_of, "bookings": len(rows),
                "in_field": sum(r["status"] == "checked_out" for r in rows),
                "overdue": sum(r["status"] == "checked_out" and r["end_at"] < as_of for r in rows),
                "deployments": rows}

    def report(self, destination, as_of):
        data = self.summary(as_of)
        rows = "".join("<tr>" + "".join(f"<td>{escape(str(r[k]))}</td>" for k in
                        ("id", "site", "equipment", "operator", "start_at", "end_at", "status")) + "</tr>"
                       for r in data["deployments"])
        html = f'''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>FieldOps Ledger</title>
<style>body{{font:16px system-ui;color:#16283d;background:#f5f7fa;margin:40px;line-height:1.5}}
main{{max-width:1250px;margin:auto}}table{{border-collapse:collapse;width:100%;background:white}}
th,td{{text-align:left;padding:12px;border:1px solid #d6dde5;font-size:13px}}th{{background:#e3ebf3}}
.scroll{{overflow:auto}}h1{{font-size:32px}}small{{color:#526478}}</style><main>
<small>LOCAL PORTFOLIO PROTOTYPE · SYNTHETIC DATA</small><h1>FieldOps Ledger</h1>
<p>Bookings: <b>{data['bookings']}</b> &nbsp; In field: <b>{data['in_field']}</b> &nbsp; Overdue: <b>{data['overdue']}</b></p>
<p>Current stored state. Overdue reference time: {escape(data['as_of'])}. Overdue means checked out past the planned return time.</p>
<div class="scroll"><table><tr><th>ID</th><th>Site</th><th>Equipment</th><th>Operator</th><th>Start UTC</th><th>End UTC</th><th>Status</th></tr>{rows}</table></div>
<p>Regenerate this file after changes. It is a static report.</p></main></html>'''
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(html, encoding="utf-8")
        return data

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", default="var/fieldops.db")
    sub = p.add_subparsers(dest="command", required=True)
    for command in ("site", "equipment"):
        s = sub.add_parser(command); s.add_argument("id"); s.add_argument("name")
    s = sub.add_parser("maintenance"); s.add_argument("equipment_id"); s.add_argument("state", choices=["on", "off"])
    s = sub.add_parser("reserve")
    for arg in ("id", "site_id", "equipment_id", "operator", "start", "end", "actor"):
        s.add_argument(arg)
    s = sub.add_parser("move"); s.add_argument("id")
    s.add_argument("status", choices=["checked_out", "returned", "cancelled"])
    s.add_argument("actor"); s.add_argument("at")
    s = sub.add_parser("report"); s.add_argument("--at", required=True); s.add_argument("--out", default="var/dashboard.html")
    args = p.parse_args()
    ledger = Ledger(args.db)
    try:
        if args.command == "site": ledger.add_site(args.id, args.name)
        elif args.command == "equipment": ledger.add_equipment(args.id, args.name)
        elif args.command == "maintenance": ledger.maintenance(args.equipment_id, args.state == "on")
        elif args.command == "reserve": ledger.reserve(args.id, args.site_id, args.equipment_id, args.operator, args.start, args.end, args.actor)
        elif args.command == "move": ledger.transition(args.id, args.status, args.actor, args.at)
        else: print(json.dumps(ledger.report(args.out, args.at), indent=2))
    except (DomainError, sqlite3.IntegrityError, sqlite3.OperationalError) as exc:
        p.exit(2, f"Error: {exc}\n")
    finally:
        ledger.close()

if __name__ == "__main__":
    main()
