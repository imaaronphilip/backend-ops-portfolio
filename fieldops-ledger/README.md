# FieldOps Ledger

A local equipment and deployment tracker for a small field team. A coordinator reserves a camera rig for a site and operator. The operator checks it out and records its return. The report shows bookings, equipment in the field, and overdue returns.

## Run the demo

From this folder, with Python 3.11+ installed:

```bash
python demo.py
python -m unittest discover -s tests -v
```

Open `var/dashboard.html`. The fictional demo creates two valid bookings, rejects a third that overlaps, and shows one overdue rig. It does not delete existing demo data. Use `python demo.py --out var-second` for another fresh run.

## Create your own fictional booking

The CLI uses `var/fieldops.db`, separate from the demo database. These commands assume a new database:

```bash
python app.py site S1 "Training kitchen"
python app.py equipment R1 "Camera rig 1"
python app.py reserve D1 S1 R1 operator-a 2026-11-20T09:00:00Z 2026-11-20T11:00:00Z coordinator
python app.py move D1 checked_out operator-a 2026-11-20T09:00:00Z
python app.py report --at 2026-11-20T12:00:00Z --out var/my-report.html
python app.py move D1 returned operator-a 2026-11-20T12:10:00Z
python app.py report --at 2026-11-20T12:15:00Z --out var/my-report.html
```

The first report has one overdue rig; the regenerated report has none. `Z` means UTC. An Indian time such as `2026-11-20T14:30:00+05:30` is normalized to UTC. A timestamp without a timezone is rejected. Use `python app.py --help` for the command list. Put `--db path/to/file.db` before the command to choose a different database.

## Data model and rules

| Table | One row represents |
| --- | --- |
| `sites` | A collection site |
| `equipment` | One equipment item |
| `deployments` | One equipment reservation with its current state |
| `audit_events` | One recorded reservation or state change |

Active bookings use half-open windows: the end of one booking may equal the start of the next. SQL triggers reject overlapping planned or checked-out reservations. A partial unique index prevents two active checkouts of the same item, including an earlier booking that is overdue. Foreign keys reject missing sites or equipment.

The application allows `planned -> checked_out -> returned`, or `planned -> cancelled`. Checkout must fall inside the reservation window. Return cannot precede checkout. Maintenance requires no active bookings, and equipment in maintenance cannot be reserved. A returned or cancelled reservation releases its window.

Each booking or transition and its audit entry share one transaction. `BEGIN IMMEDIATE` obtains the SQLite write transaction before checking and changing state. A two-connection test checks that concurrent conflicting reservations produce one successful booking. Values are passed as SQL parameters; HTML report cells are escaped.

`summary(as_of)` uses the current stored booking states and the supplied reference clock to calculate overdue equipment. It does not reconstruct historical states. The audit table is append-only through triggers, but a database owner can alter those triggers; it is not tamper-proof. Actor names are labels supplied by the caller.

## Operating notes

Add sites and equipment once, then reserve with unique deployment IDs. Check out equipment at handover and return it after receipt. Regenerate the report after changes. If a reservation fails, read the error and use another item or time; failed writes do not leave partial audit records.

Stop all writers before copying the database for a simple local backup. In a production version, use the database backup API, define retention, and test restoration. Do not put operational databases in GitHub.

## Scope and next step

This prototype has no login, API, live web interface, notifications, recurring bookings, rescheduling command, or production deployment. Bookings, maintenance and state transitions should go through the application; direct database editing can bypass application rules. There is no multi-equipment booking or operator double-booking check.

A useful next feature is a read-only equipment availability command. Define the overlap rule, add one test for a free slot and one for a conflicting slot, then implement it. For a MySQL/PostgreSQL port, revisit concurrency and overlap enforcement; SQLite's triggers and partial indexes are not a drop-in cross-database schema.

See `queries.sql` for reporting examples and `tests/test_app.py` for executable failure cases.
