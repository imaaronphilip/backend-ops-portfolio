# Python and SQL operations portfolio

Three local prototypes for problems that field and research teams face: equipment double-booking, unreliable recording metadata, and incomplete sample histories. The projects use Python 3.11+ and SQLite, with no third-party dependencies.

| Project | Problem | Main engineering work |
| --- | --- | --- |
| [FieldOps Ledger](fieldops-ledger/README.md) | Two teams reserve the same equipment, or a return is missed | Relational schema, overlap checks, transactional state changes, audit trail |
| [CaptureCheck](capturecheck/README.md) | Repeated uploads and bad metadata distort collection reports | CSV validation, idempotent ingestion, conflict handling, SQL quality reports |
| [LabChain](labchain/README.md) | Sample handoffs and temperature observations are difficult to trace | Event history, state transitions, configurable range checks, trace reports |

These are local portfolio prototypes using fictional data. They have no production users, cloud deployment, HTTP API, or connection to Human Archive. They were drafted with AI assistance and exercised in a development environment. Before presenting them as your work, run them, read the code, change a feature, and be able to explain the tests and limitations. Keep this provenance accurate as you develop them.

## Start here

Install Python 3.11 or later. On Windows, use `py` in place of `python` if needed. Open a terminal in this folder:

```bash
python verify.py
```

This runs every test suite and all three demos in temporary directories. It exits with a nonzero status if any test or demo fails. Then try a project:

```bash
cd fieldops-ledger
python demo.py
```

Open `var/dashboard.html` in your browser. See the project README for commands you can change and repeat. Do the same in `capturecheck` and `labchain`; their demos also create browser-readable reports. Demos use separate databases from the CLI default, and only populate a new demo folder. To rerun without deleting your work, choose a fresh folder with `--out`.

## Read these next

- [Interview walkthrough](docs/INTERVIEW_WALKTHROUGH.md): plain-English explanations, exercises, and questions.
- [GitHub upload instructions](docs/GITHUB_SETUP.md): upload the code and add your real profile link to the resume.
- [Validation report](docs/VALIDATION.md): the checks performed for this delivery.

## Structure

Each project has its own `app.py`, `schema.sql`, `queries.sql`, `demo.py`, `tests/`, and README. The quality and sample projects also include input CSV files. Run commands from the relevant project folder; the projects do not depend on each other. A GitHub Actions workflow runs `verify.py` for Python 3.11 and 3.12.

## Boundaries

SQLite keeps setup simple and lets the code demonstrate SQL, constraints and transactions. This does not establish production PostgreSQL/MySQL experience. Static HTML reports are regenerated on demand; they are not live dashboards. Local actor names are audit labels, not authenticated identities. An audit table protected by database triggers is not a tamper-proof compliance system. Use synthetic records only until authentication, access controls, migrations, backups, and operational review have been added.
