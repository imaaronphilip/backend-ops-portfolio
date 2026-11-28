"""Validate a recording manifest before its metadata enters collection reports."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from html import escape
import io
import json
import math
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parent
FIELDS = ("recording_id", "site_id", "operator_id", "captured_at", "uploaded_at",
          "duration_s", "fps", "dropped_fraction", "content_sha256")
MAX_MANIFEST_BYTES = 10 * 1024 * 1024

class ValidationError(ValueError):
    pass

def moment(value):
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            raise ValueError("timezone missing")
        return result.astimezone(timezone.utc)
    except (ValueError, AttributeError) as exc:
        raise ValidationError("invalid_timestamp_or_missing_timezone") from exc

def normalized(row):
    if set(row) != set(FIELDS) or any(row[k] is None or not str(row[k]).strip() for k in FIELDS):
        raise ValidationError("missing_or_extra_fields")
    data = {k: row[k].strip() for k in FIELDS}
    for k in ("recording_id", "site_id", "operator_id"):
        if len(data[k]) > 100:
            raise ValidationError("identifier_too_long")
    for k in ("duration_s", "fps", "dropped_fraction"):
        try:
            data[k] = float(data[k])
        except ValueError as exc:
            raise ValidationError("invalid_number") from exc
        if not math.isfinite(data[k]):
            raise ValidationError("non_finite_number")
    if not 0 < data["duration_s"] <= 86400 or not 0 < data["fps"] <= 1000 or not 0 <= data["dropped_fraction"] <= 1:
        raise ValidationError("number_out_of_bounds")
    captured, uploaded = moment(data["captured_at"]), moment(data["uploaded_at"])
    try:
        finished = captured + timedelta(seconds=data["duration_s"])
    except OverflowError as exc:
        raise ValidationError("timestamp_out_of_bounds") from exc
    if uploaded < finished:
        raise ValidationError("upload_precedes_recording_end")
    data["captured_at"] = captured.isoformat(timespec="microseconds")
    data["uploaded_at"] = uploaded.isoformat(timespec="microseconds")
    data["content_sha256"] = data["content_sha256"].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", data["content_sha256"]):
        raise ValidationError("invalid_content_sha256")
    issues = []
    if data["duration_s"] < 30: issues.append("short_recording")
    if data["fps"] < 24: issues.append("low_frame_rate")
    if data["dropped_fraction"] > 0.05: issues.append("frame_drops")
    if uploaded - finished > timedelta(hours=24): issues.append("late_upload")
    fingerprint = sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return data, issues, fingerprint

def spreadsheet_safe(value):
    """Stop exported untrusted text becoming a spreadsheet formula."""
    value = str(value)
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value

class QualityStore:
    def __init__(self, path):
        path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript((ROOT / "schema.sql").read_text())

    def close(self): self.db.close()

    def ingest(self, manifest):
        manifest = Path(manifest)
        if manifest.stat().st_size > MAX_MANIFEST_BYTES:
            raise ValidationError("manifest_exceeds_10_MiB")
        blob = manifest.read_bytes()
        try:
            reader = csv.DictReader(io.StringIO(blob.decode("utf-8-sig"), newline=""))
            if len(reader.fieldnames or []) != len(FIELDS) or set(reader.fieldnames) != set(FIELDS):
                raise ValidationError("CSV_header_must_match_documented_fields")
        except UnicodeError as exc:
            raise ValidationError("manifest_must_be_UTF8") from exc
        counts = {k: 0 for k in ("accepted", "review", "duplicate", "rejected")}
        self.db.execute("BEGIN IMMEDIATE")
        try:
            run_id = self.db.execute("INSERT INTO runs(file_name,file_sha256,processed_at) VALUES (?,?,?)",
                (manifest.name, sha256(blob).hexdigest(), datetime.now(timezone.utc).isoformat())).lastrowid
            for row in reader:
                # csv.line_num is the physical line on which this record ends.
                line_number = reader.line_num
                try:
                    data, issues, fingerprint = normalized(row)
                    old = self.db.execute("SELECT fingerprint FROM recordings WHERE recording_id=?", (data["recording_id"],)).fetchone()
                    if old:
                        if old["fingerprint"] != fingerprint:
                            raise ValidationError("recording_id_conflict")
                        outcome, reasons = "duplicate", []
                    elif self.db.execute("SELECT 1 FROM recordings WHERE content_sha256=?", (data["content_sha256"],)).fetchone():
                        raise ValidationError("content_already_registered_under_another_id")
                    else:
                        outcome, reasons = ("review" if issues else "accepted"), issues
                        self.db.execute(
                            "INSERT INTO recordings(recording_id,site_id,operator_id,captured_at,uploaded_at,duration_s,fps,"
                            "dropped_fraction,content_sha256,fingerprint,status,issues_json,first_run_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            tuple(data[k] for k in FIELDS) + (fingerprint, outcome, json.dumps(issues), run_id))
                except ValidationError as exc:
                    outcome, reasons = "rejected", [str(exc)]
                self.db.execute("INSERT INTO row_results(run_id,line_number,recording_id,outcome,reasons_json,raw_json) VALUES (?,?,?,?,?,?)",
                    (run_id, line_number, row.get("recording_id"), outcome, json.dumps(reasons), json.dumps(row)))
                counts[outcome] += 1
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return {"run_id": run_id, "rows": sum(counts.values()), **counts}

    def summary(self):
        sites = [dict(r) for r in self.db.execute(
            "SELECT site_id,COUNT(*) AS unique_recordings,"
            "SUM(CASE WHEN status='accepted' THEN 1 ELSE 0 END) AS accepted,"
            "SUM(CASE WHEN status='review' THEN 1 ELSE 0 END) AS review,"
            "SUM(CASE WHEN status='accepted' THEN duration_s ELSE 0 END) / 3600.0 AS accepted_hours "
            "FROM recordings GROUP BY site_id ORDER BY site_id")]
        return {"unique_recordings": sum(s["unique_recordings"] for s in sites),
                "accepted": sum(s["accepted"] for s in sites),
                "review": sum(s["review"] for s in sites), "sites": sites}

    def report(self, out):
        out = Path(out); out.mkdir(parents=True, exist_ok=True)
        data = self.summary()
        rejected = [dict(r) for r in self.db.execute("SELECT run_id,line_number,recording_id,reasons_json,raw_json FROM row_results WHERE outcome='rejected' ORDER BY id")]
        with (out / "quarantine.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(("run_id", "line_number", "recording_id", "reasons_json", "raw_json"))
            for row in rejected: writer.writerow([spreadsheet_safe(v) for v in row.values()])
        rows = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in (
            s["site_id"], s["unique_recordings"], s["accepted"], s["review"], f"{s['accepted_hours']:.3f}")) + "</tr>" for s in data["sites"])
        reviews = [dict(r) for r in self.db.execute("SELECT recording_id,issues_json FROM recordings WHERE status='review' ORDER BY recording_id")]
        review_rows = "".join(f"<tr><td>{escape(r['recording_id'])}</td><td>{escape(', '.join(json.loads(r['issues_json'])))}</td></tr>" for r in reviews)
        html = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CaptureCheck quality report</title><style>body{{font:16px system-ui;background:#f5f7fa;color:#16283d;margin:40px;line-height:1.5}}main{{max-width:1050px;margin:auto}}
table{{border-collapse:collapse;width:100%;background:white}}td,th{{text-align:left;border:1px solid #d6dde5;padding:12px}}th{{background:#e3ebf3}}small{{color:#526478}}</style>
<main><small>LOCAL PORTFOLIO PROTOTYPE · SYNTHETIC DATA</small><h1>CaptureCheck</h1>
<p>Unique recordings: <b>{data['unique_recordings']}</b> &nbsp; Accepted: <b>{data['accepted']}</b> &nbsp; Awaiting review: <b>{data['review']}</b></p>
<table><tr><th>Site</th><th>Unique recordings</th><th>Accepted</th><th>Review</th><th>Accepted hours</th></tr>{rows}</table>
<p>Totals use unique persisted recordings. Retries and rejected rows do not increase these totals. Review recordings contribute zero accepted hours.</p>
<h2>Review queue</h2><table><tr><th>Recording</th><th>Issues</th></tr>{review_rows}</table>
<p>Rejected row attempts: {len(rejected)}. See <a href="quarantine.csv">quarantine.csv</a> for input and reasons. Repeated bad uploads create repeated attempt records.</p>
<p>Static metadata report. This tool does not inspect video, verify consent, or compute file checksums from recording files.</p></main></html>'''
        (out / "dashboard.html").write_text(html, encoding="utf-8")
        (out / "summary.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
        return data

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", default="var/capturecheck.db")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("ingest"); s.add_argument("csv_file")
    s = sub.add_parser("report"); s.add_argument("--out", default="var/report")
    args = p.parse_args(); store = QualityStore(args.db)
    try:
        result = store.ingest(args.csv_file) if args.command == "ingest" else store.report(args.out)
        print(json.dumps(result, indent=2))
    except (ValidationError, OSError, sqlite3.Error, csv.Error) as exc:
        p.exit(2, f"Error: {exc}\n")
    finally: store.close()

if __name__ == "__main__": main()
