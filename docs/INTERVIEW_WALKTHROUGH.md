# Understand the projects before discussing them

Start with FieldOps Ledger. Read `schema.sql`, follow one command into `app.py`, then find the corresponding test. Repeat with the other projects. A strong explanation follows one input through validation, a database write, and the resulting report.

## What the pieces do

| Term | Meaning here |
| --- | --- |
| Python | Validates input, controls workflows and formats output |
| SQL | Creates, reads and protects structured records |
| SQLite | Stores the database in a local file |
| CLI | Commands typed into a terminal instead of an HTTP request or app screen |
| Primary key | The unique identity of a record |
| Foreign key | A reference that must point to an existing related record |
| Transaction | Changes that succeed together or roll back together |
| Idempotency | Retrying the same operation does not create extra business records |
| Audit event | A record of an action and the supplied actor/time |
| Test | A repeatable check of an expected behavior, including failures |

These tools use a CLI; they do not implement APIs. A future API would be another way to call the same domain operations, with request validation, authentication and response/error contracts. Avoid claiming API experience from these projects.

## FieldOps Ledger

Follow `reserve()` in `app.py`. It normalizes timestamps, rejects an invalid interval, begins a write transaction, checks equipment, inserts the booking, and inserts an audit event. The SQL trigger checks whether the equipment already has an overlapping active booking. If a constraint fails, the transaction rolls back.

Be able to explain the overlap expression: `new_start < old_end AND new_end > old_start`. Two bookings that meet exactly at the end/start boundary do not overlap. Separately, a unique partial index prevents checking out a rig that has not actually returned, even if the next planned window has started.

Exercise: add an `available` command that takes equipment, start and end times. Use the same time normalization. Keep the authoritative conflict check inside `reserve()` because an availability response can become stale before booking.

## CaptureCheck

Follow a CSV row through `normalized()`. It checks fields, numeric bounds, timestamps and checksum format. The code creates a canonical JSON payload and hashes that payload. The fingerprint is about metadata equality; the supplied content checksum refers to the recording file and is not independently verified here.

An existing recording ID with the same fingerprint is a retry. The same ID with different metadata is a conflict, so the old record stays unchanged and the new row is quarantined. A different ID with the same content checksum is also rejected. A malformed row does not prevent other valid rows in the manifest from being processed.

Exercise: add a configurable minimum frame rate and preserve the policy version used for each import. Think about why simply changing the threshold should not silently rewrite old quality decisions.

## LabChain

Follow `handoff()`. It first detects retries, then loads the last handoff, checks the next permitted state and timestamp, and appends an event. The sample's current state is derived from the latest event. This avoids inconsistent copies such as a sample row saying `processed` while the event history ends at `received`.

For readings, the tool counts observed values outside the configured range. A sample with no readings is `no_readings`, not a pass. It does not estimate how long a sample stayed outside range.

Exercise: add a report for missing observation gaps. Decide how a gap differs from a measured excursion. Write down those rules and test the first/last readings and empty history.

## Questions to practise

1. Why use separate tables rather than one large spreadsheet? Explain stable IDs, references, constraints and reporting grain.
2. What happens when the same input is retried? Explain the project's exact contract; FieldOps reservation IDs reject duplicates, while CaptureCheck and LabChain have explicit retry handling for selected operations.
3. Why is an application-only availability check insufficient? Explain concurrent requests and database enforcement.
4. What does `BEGIN IMMEDIATE` do here? It begins a write transaction before the check-and-write sequence. SQLite permits one writer at a time; this is not evidence of large-scale throughput.
5. Why bind parameters? Input stays a value instead of becoming part of the SQL program.
6. Why normalize timezones? Two textual times can represent the same moment; fixed-width UTC values make chronological comparisons consistent.
7. Why do joins sometimes inflate counts? Joining two one-to-many histories can multiply rows. Aggregate at the intended grain first.
8. What is missing for production? Authentication, authorization, migrations, recoverable backups, observability, performance tests and operational ownership. The exact requirements depend on users and deployment.
9. How would you move to MySQL/PostgreSQL? Replace the connection layer, adapt SQL/types/placeholders, design locking and overlap constraints for that database, add migrations, and run integration/concurrency tests. Do not describe it as just changing a connection string.
10. What did you personally do? Explain the AI-assisted starting point and the parts you ran, reviewed, changed and debugged. Do not claim months of independent development or real user adoption.

## A realistic learning order

Begin with Python functions, dictionaries, exceptions and file I/O. Then practise `SELECT`, joins, `GROUP BY`, keys, constraints and transactions. Run the demos and trace a failed test. Make one small code change and commit it. After that, implement one project against MySQL and verify the same behavior. Learn a small API framework once you can explain the existing command-line operations.

There is no honest short deadline that guarantees readiness for a production engineering role. Your first goal is to explain and modify these programs without relying on memorized descriptions.

Official references, accessed 20 November 2026:

- [Python sqlite3 documentation](https://docs.python.org/3/library/sqlite3.html)
- [Python unittest documentation](https://docs.python.org/3/library/unittest.html)
- [SQLite transactions](https://www.sqlite.org/lang_transaction.html)
