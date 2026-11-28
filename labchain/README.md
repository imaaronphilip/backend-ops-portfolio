# LabChain

A local sample traceability prototype connecting biotechnology workflows with Python and SQL. It records collection, receipt and processing handoffs, imports temperature observations, and produces a history for each fictional sample.

## Run

```bash
python demo.py
python -m unittest discover -s tests -v
```

Open `var/dashboard.html`. The demo has three samples. One has an out-of-range observation, one has observations within its configured limits, and one has no observations. The import inserts four readings, ignores an exact retry, and reports two rejected rows. The demo also rejects processing a sample before it has been received.

## Try the command line

These commands use the separate default database `var/labchain.db`:

```bash
python app.py collect SAMPLE-A "Fictional research sample" 2 8 2026-11-20T09:00:00Z collector "Field station"
python app.py collect SAMPLE-B "Fictional research sample" 2 8 2026-11-20T09:00:00Z collector "Field station"
python app.py handoff HANDOFF-1 SAMPLE-A received technician Lab 2026-11-20T09:30:00Z
python app.py import-readings data/readings.csv
python app.py trace SAMPLE-A
python app.py report --out var/my-report
```

The 2 and 8 are fictional lower/upper temperature limits in degrees Celsius. They are not validated storage guidance for real samples. Pick a fresh output directory for each demo rerun. Use `--db path.db` before the command to work with another database.

## Model and workflow

| Table | One row represents |
| --- | --- |
| `samples` | One sample definition and its fixed illustrative limits |
| `handoffs` | One collection or custody-state event |
| `readings` | One timestamped observation with a stable reading ID |

The supported sequence is `collected -> received -> processed`. Each handoff records an actor label, location and timezone-aware timestamp. A handoff cannot go backwards in time. The latest state is derived from the event sequence instead of storing another copy on the sample row.

An exact event retry returns `duplicate`, even after later events have occurred. Reusing an event ID with different data raises an error. The `collect:` prefix is reserved for initial collection events. Repeating collection itself raises an error; it is not an idempotent command. Collection and its first handoff are atomic.

Readings may arrive out of order and are sorted by their recorded time when queried. They cannot predate collection or refer to an unknown sample. Reusing the same reading ID with the same normalized values is safe; changing those values is a conflict. Application transactions protect these checks and inserts.

Temperature values outside the sample's inclusive limits create review flags. Values equal to either limit are within range. A sample with no readings is explicitly marked `no_readings`. The report counts observations, not the duration of an excursion: it cannot infer what happened between observations.

## Import contract

`data/readings.csv` documents the header: `reading_id,sample_id,recorded_at,temperature_c`. Timestamps require a timezone; numeric values must be finite. Invalid data rows return their line and reason while valid readings are committed individually. A malformed CSV stream or unexpected failure can leave earlier valid rows committed; stable IDs make a retry safe. Read the per-row error output instead of treating a successful command exit as proof every row passed.

`queries.sql` explains how to aggregate readings before joining handoff histories, avoiding a common one-to-many join that multiplies counts. `trace()` also reads each relation separately, preserving the same grain.

## Scope and operating notes

Use synthetic data. This is an educational prototype, not a clinical decision system, regulatory compliance product or sample-release authority. It has no barcode hardware, sensor integration, authenticated users, approvals, tamper-resistant storage, or continuous monitoring. Readings are accepted after processing because this prototype does not define a monitoring end time. Limits and events are immutable; corrections need an explicit versioned design.

Record collection, receipt and processing when those events happen. Import observations, inspect all errors, review out-of-range values, and regenerate the report. Stop writers before a simple local database copy; a deployed version would need tested backups and access controls.

A useful next feature is a configurable missing-reading-gap report. Define how to treat long gaps and write tests before trying to estimate time spent outside limits. Keep any inference separate from directly observed temperatures.
