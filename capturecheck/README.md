# CaptureCheck

A recording-manifest quality gate. Field teams may resend a file after an upload interruption, submit malformed metadata, or reuse an identifier with changed values. This tool preserves valid records, records row-level failures, and reports collection totals without counting successful retries again.

## Run

```bash
python demo.py
python -m unittest discover -s tests -v
```

Open `var/dashboard.html`. The eight-row demo produces two accepted recordings, two awaiting review, one duplicate and three rejected rows. Reimporting the file produces five duplicates and three rejections; the stored unique recording count remains four. The five duplicates include two appearances of `REC001` in the input.

For your own synthetic manifest, the CLI uses a separate `var/capturecheck.db`:

```bash
python app.py ingest data/manifest.csv
python app.py ingest data/manifest.csv
python app.py report --out var/my-report
```

The report folder contains HTML, a JSON summary, and a quarantine CSV. There are no packages to install. Use a fresh `--out` folder to rerun the demo; use `--db` before an app command to select a different database.

## Input contract

Use UTF-8 CSV with exactly these header names. Column order may vary; duplicate or missing headers are rejected.

| Column | Meaning |
| --- | --- |
| `recording_id` | Stable identifier supplied by the source |
| `site_id`, `operator_id` | Non-empty fictional source labels |
| `captured_at`, `uploaded_at` | ISO timestamps with explicit timezones |
| `duration_s` | Positive duration, no more than 86,400 seconds |
| `fps` | Positive frame rate, no more than 1,000 |
| `dropped_fraction` | Fraction between 0 and 1 |
| `content_sha256` | Source-supplied 64-character hexadecimal checksum |

The checksum is supplied metadata. This application does not open recording files or calculate their checksums. It validates its format and uses it to detect repeated content. Site/operator labels are not checked against a real registry. The 10 MiB manifest cap keeps this a bounded local import.

## Outcomes

| Outcome | Handling |
| --- | --- |
| Accepted | Insert one immutable recording and count its duration in accepted hours |
| Review | Store a valid recording with quality flags, excluding it from accepted hours |
| Duplicate | Same ID and normalized payload; leave the existing recording unchanged |
| Rejected | Preserve input and reason in the run's results without inserting a recording |

Review thresholds are illustrative: duration below 30 seconds, frame rate below 24, dropped fraction above 0.05, or upload more than 24 hours after recording ended. Values exactly on those boundaries pass. Thresholds live in `normalized()`; they are not Human Archive's policies.

Malformed numbers, non-finite numbers such as `NaN`, impossible time ordering, conflicting IDs, and identical checksums under different IDs are rejected. A rejected ID has no stored recording and can be corrected and retried. An existing accepted/review record is immutable: do not silently overwrite it. A future corrections feature should preserve versions and explicit approval.

## SQL and transaction choices

`recordings` has one row per unique recording. `runs` has one row per import attempt; `row_results` has one row per CSV record within a run. A normalized payload fingerprint makes `600` and `600.0` equivalent. Every import uses one transaction: expected row validation failures are recorded and processing continues, while an unexpected database/CSV processing failure rolls back the import.

Reports aggregate unique recordings by site. Repeated rejected attempts remain visible in the quarantine audit, but do not affect accepted recording totals. This distinction avoids mixing an ingestion-attempt denominator with a recording denominator. Exported text is escaped for HTML and guarded against spreadsheet formula interpretation in the quarantine CSV.

## Operating notes and limitations

Run `ingest`, inspect the counts and review queue, then inspect quarantine reasons. Correct rejected source rows and retry. Regenerate reports after each import. Keep source manifests and database backups under a defined retention policy; never upload private recordings or real operator data to this demonstration repository.

The prototype checks metadata, not image quality, consent, sensor alignment, file integrity, or identity. It has no API, object storage integration, job queue, UI for approving reviews, or production performance benchmark. Static report generation reads the local database on demand.

A useful next feature is a JSON threshold configuration file with validation and a saved policy version on each run. Reprocessing under changed policies needs an explicit versioning design before immutable records can be reassessed.
