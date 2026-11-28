"""Trace fictional laboratory samples and flag out-of-range observations."""
import argparse
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
from html import escape
import json
import math
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent

class DomainError(ValueError): pass

def required(value):
    if not isinstance(value, str) or not value.strip():
        raise DomainError("Text fields must not be blank")
    return value.strip()

def timestamp(value):
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None: raise ValueError("Timezone required")
        return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, AttributeError) as exc:
        raise DomainError("Use ISO timestamps with a timezone") from exc

def finite(value):
    try: number = float(value)
    except (ValueError, TypeError) as exc: raise DomainError("Invalid temperature") from exc
    if not math.isfinite(number): raise DomainError("Temperature must be finite")
    return number

class SampleStore:
    def __init__(self, path):
        path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript((ROOT / "schema.sql").read_text())

    def close(self): self.db.close()

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    def collect(self, sample_id, label, lower, upper, at, actor, location):
        sample_id, label, actor, location = map(required, (sample_id, label, actor, location))
        lower, upper, at = finite(lower), finite(upper), timestamp(at)
        if lower > upper: raise DomainError("Lower limit cannot exceed upper limit")
        with self.transaction():
            self.db.execute("INSERT INTO samples VALUES (?,?,?,?,?)", (sample_id, label, lower, upper, at))
            self.db.execute("INSERT INTO handoffs(event_id,sample_id,state,actor,location,occurred_at) VALUES (?,?,?,?,?,?)",
                ("collect:" + sample_id, sample_id, "collected", actor, location, at))

    def handoff(self, event_id, sample_id, state, actor, location, at):
        event_id, sample_id, actor, location = map(required, (event_id, sample_id, actor, location))
        if event_id.startswith("collect:"): raise DomainError("collect: is a reserved event ID prefix")
        at = timestamp(at)
        with self.transaction():
            old = self.db.execute("SELECT sample_id,state,actor,location,occurred_at FROM handoffs WHERE event_id=?", (event_id,)).fetchone()
            payload = (sample_id, state, actor, location, at)
            if old:
                if tuple(old) == payload: return "duplicate"
                raise DomainError("Event ID reused with different data")
            last = self.db.execute("SELECT state,occurred_at FROM handoffs WHERE sample_id=? ORDER BY sequence DESC LIMIT 1", (sample_id,)).fetchone()
            if last is None: raise DomainError("Unknown sample")
            if {"collected":"received", "received":"processed"}.get(last["state"]) != state:
                raise DomainError("Expected collected -> received -> processed")
            if at < last["occurred_at"]: raise DomainError("Handoff time cannot go backwards")
            self.db.execute("INSERT INTO handoffs(event_id,sample_id,state,actor,location,occurred_at) VALUES (?,?,?,?,?,?)", (event_id,) + payload)
        return "inserted"

    def reading(self, reading_id, sample_id, at, temperature):
        reading_id, sample_id = required(reading_id), required(sample_id)
        at, temperature = timestamp(at), finite(temperature)
        with self.transaction():
            old = self.db.execute("SELECT sample_id,recorded_at,temperature_c FROM readings WHERE reading_id=?", (reading_id,)).fetchone()
            payload = (sample_id, at, temperature)
            if old:
                if tuple(old) == payload: return "duplicate"
                raise DomainError("Reading ID reused with different data")
            sample = self.db.execute("SELECT collected_at FROM samples WHERE id=?", (sample_id,)).fetchone()
            if sample is None: raise DomainError("Unknown sample")
            if at < sample["collected_at"]: raise DomainError("Reading precedes collection")
            self.db.execute("INSERT INTO readings VALUES (?,?,?,?)", (reading_id,) + payload)
        return "inserted"

    def import_readings(self, path):
        result = {"inserted":0, "duplicate":0, "rejected":0, "errors":[]}
        with Path(path).open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            columns = {"reading_id", "sample_id", "recorded_at", "temperature_c"}
            if len(reader.fieldnames or []) != 4 or set(reader.fieldnames) != columns:
                raise DomainError("CSV header must be reading_id,sample_id,recorded_at,temperature_c")
            for row in reader:
                try:
                    if set(row) != columns or any(v is None for v in row.values()):
                        raise DomainError("Missing or extra CSV columns")
                    status = self.reading(row["reading_id"], row["sample_id"], row["recorded_at"], row["temperature_c"])
                    result[status] += 1
                except DomainError as exc:
                    result["rejected"] += 1
                    result["errors"].append({"line":reader.line_num, "reason":str(exc)})
        return result

    def trace(self, sample_id):
        sample = self.db.execute("SELECT * FROM samples WHERE id=?", (sample_id,)).fetchone()
        if sample is None: raise DomainError("Unknown sample")
        events = [dict(r) for r in self.db.execute("SELECT event_id,state,actor,location,occurred_at FROM handoffs WHERE sample_id=? ORDER BY sequence", (sample_id,))]
        readings = [dict(r) for r in self.db.execute("SELECT reading_id,recorded_at,temperature_c FROM readings WHERE sample_id=? ORDER BY recorded_at,reading_id", (sample_id,))]
        excursions = [r for r in readings if r["temperature_c"] < sample["lower_c"] or r["temperature_c"] > sample["upper_c"]]
        return {"sample":dict(sample), "state":events[-1]["state"], "events":events,
                "readings":readings, "excursion_observations":len(excursions),
                "review_status":"no_readings" if not readings else ("review" if excursions else "within_configured_range")}

    def report(self, out):
        out = Path(out); out.mkdir(parents=True, exist_ok=True)
        samples = [self.trace(r[0]) for r in self.db.execute("SELECT id FROM samples ORDER BY id").fetchall()]
        data = {"sample_count":len(samples), "review_count":sum(s["review_status"] == "review" for s in samples),
                "no_readings":sum(s["review_status"] == "no_readings" for s in samples), "samples":samples}
        rows = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in (
            t["sample"]["id"], t["state"], len(t["readings"]), t["excursion_observations"], t["review_status"])) + "</tr>" for t in samples)
        details = ""
        for t in samples:
            details += f"<h2>{escape(t['sample']['id'])} handoff history</h2><ol>"
            for event in t["events"]:
                details += "<li>" + escape(f"{event['occurred_at']} | {event['state']} | {event['actor']} | {event['location']}") + "</li>"
            details += "</ol>"
        html = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>LabChain trace report</title><style>body{{font:16px system-ui;line-height:1.5;color:#16283d;background:#f5f7fa;margin:40px}}main{{max-width:1050px;margin:auto}}
table{{border-collapse:collapse;width:100%;background:white}}td,th{{border:1px solid #d6dde5;padding:12px;text-align:left}}th{{background:#e3ebf3}}small{{color:#526478}}</style>
<main><small>LOCAL PORTFOLIO PROTOTYPE · SYNTHETIC DATA</small><h1>LabChain</h1><p>Samples: <b>{data['sample_count']}</b> &nbsp; With excursions: <b>{data['review_count']}</b> &nbsp; No readings: <b>{data['no_readings']}</b></p>
<table><tr><th>Sample</th><th>Latest state</th><th>Readings</th><th>Excursion observations</th><th>Review status</th></tr>{rows}</table>{details}
<p>Limits are fictional per-sample settings. Out-of-range observations are review flags, not clinical or sample-release decisions. Missing readings are reported separately; this report does not infer continuous temperature history.</p></main></html>'''
        (out / "dashboard.html").write_text(html, encoding="utf-8")
        (out / "summary.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        return data

def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("--db", default="var/labchain.db")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("collect")
    for arg in ("id","label","lower","upper","at","actor","location"): s.add_argument(arg)
    s = sub.add_parser("handoff")
    for arg in ("event_id","sample_id","state","actor","location","at"): s.add_argument(arg)
    s = sub.add_parser("import-readings"); s.add_argument("csv_file")
    s = sub.add_parser("trace"); s.add_argument("sample_id")
    s = sub.add_parser("report"); s.add_argument("--out", default="var/report")
    args = p.parse_args(); store = SampleStore(args.db)
    try:
        if args.command == "collect":
            store.collect(args.id,args.label,args.lower,args.upper,args.at,args.actor,args.location); result = {"status":"collected"}
        elif args.command == "handoff": result = {"status":store.handoff(args.event_id,args.sample_id,args.state,args.actor,args.location,args.at)}
        elif args.command == "import-readings": result = store.import_readings(args.csv_file)
        elif args.command == "trace": result = store.trace(args.sample_id)
        else: result = store.report(args.out)
        print(json.dumps(result, indent=2))
    except (DomainError, OSError, sqlite3.Error, csv.Error) as exc:
        p.exit(2, f"Error: {exc}\n")
    finally: store.close()

if __name__ == "__main__": main()
