# Workstation model and numbering rule (member-space platform)

A small, self-contained backend slice for a member-space platform: the
**workstation** (工位) model together with the **numbering rule**
`<floor>F-<unit>-<seq>` (e.g. `3F-A01-07`), a validation function, and an
**idempotent batch generator** that turns an independent office of N
workstations into N rows without ever duplicating them.

Stack: Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL 16. A SQLite
fallback is used only so the test-suite can run without an external service;
the production path (Alembic migration, PostgreSQL CHECK constraint and partial
unique index) is what the platform is deployed on.

## What is inside

| Path | Purpose |
| --- | --- |
| `app/numbering.py` | Numbering rule: regex, `parse_code`, `validate_code`, `build_code`, `code_prefix` |
| `app/models.py` | `Workstation` SQLAlchemy model: fields, ORM validator, status enum, partial unique index, PostgreSQL-only CHECK |
| `app/schemas.py` | Pydantic request/response schemas (API returns 422 for a bad code) |
| `app/service.py` | `create_workstation` and idempotent `generate_workstations` |
| `app/api.py` | FastAPI router: `POST /api/v1/workstations`, `POST /api/v1/workstations/batch`, `GET /api/v1/workstations` |
| `app/main.py` | Application factory |
| `migrations/` | Alembic migration creating the `workstation` table, its CHECK and indexes |
| `tests/` | 55 tests covering the three acceptance criteria and edge cases |
| `scripts/verify_pg_check.py` | Proves the PostgreSQL CHECK/unique index reject bad and duplicate codes in raw SQL |
| `scripts/demo_acceptance.py` | Live walk-through of AC1/AC2/AC3 against PostgreSQL |
| `evidence/` | Real logs captured from a PostgreSQL 16 run |

## Numbering rule

```
floor := [1-9][0-9]?F            floor 1..99, no leading zero, capital F
unit  := [A-Z]{1,3}[0-9]{2}      1-3 capital letters + exactly two digits
seq   := 01..99                  two digits; 00 is not a valid workstation
code  := floor "-" unit "-" seq
```

Example: `3F-A01-07` = floor 3, space unit A01, workstation 7.

The rule is enforced in three layers:

1. **API schema** (`WorkstationCreate.code` validator) → HTTP 422.
2. **ORM validator** (`@validates("code")`) → `ValueError` before flush.
3. **Database** — a CHECK constraint using the PostgreSQL `~` operator, plus a
   partial unique index `(site_id, code) WHERE deleted_at IS NULL` so only live
   rows are unique and a soft-deleted code can be reused.

## Install

```bash
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run the tests

Default run uses a throwaway SQLite file (no external service):

```bash
python -m pytest -q
# 55 passed
```

To exercise the real production engine (PostgreSQL 16) set `TEST_DATABASE_URL`
to a database whose schema is empty; the fixtures create and drop the tables:

```bash
export TEST_DATABASE_URL="postgresql+psycopg://<user>:<password>@<host>:<port>/<db>"
python -m pytest -q
# 55 passed
```

## Run the migration

```bash
export DATABASE_URL="postgresql+psycopg://<user>:<password>@<host>:<port>/<db>"
python -m alembic upgrade head
```

The migration creates `workstation` with all shared audit columns
(`id`, `org_id`, `site_id`, `created_at`, `created_by`, `updated_at`,
`deleted_at`), the code-format CHECK, the status enum CHECK and the partial
unique index.

## Run the API

```bash
export DATABASE_URL="postgresql+psycopg://<user>:<password>@<host>:<port>/<db>"
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Create one workstation:

```bash
curl -s -X POST http://HOST:8000/api/v1/workstations \
  -H 'Content-Type: application/json' \
  -d '{"org_id":"...","site_id":"...","space_unit_id":"...","code":"3F-A01-07"}'
```

A malformed code such as `3F-A01-7` returns **422**. A duplicate live code
returns **409**.

Batch-generate an 8-workstation office:

```bash
curl -s -X POST http://HOST:8000/api/v1/workstations/batch \
  -H 'Content-Type: application/json' \
  -d '{"org_id":"...","site_id":"...","space_unit_id":"...","floor_no":3,"unit_code":"A01","count":8}'
# {"requested":8,"created":8,"existed":0,"codes":["3F-A01-01",...]}
```

Calling it again returns `created=0, existed=8` — no duplicates.

## PostgreSQL storage-layer proof

```bash
export RAW_PG_DSN="postgresql://<user>:<password>@<host>:<port>/<db>"
python scripts/verify_pg_check.py
# PASS valid code accepted by storage layer
# PASS storage layer rejected bad code: 3F-A01-7
# ...
# RESULT: OK
```

## Acceptance evidence

Real logs from a PostgreSQL 16.16 run are in `evidence/`:

* `evidence/pytest_pg16.log` — 55 passed.
* `evidence/demo_acceptance.log` — AC1 rejects bad codes (0 rows), AC2 creates
  8, AC3 second run creates 0 / 8 already exist.
* `evidence/verify_pg_check.log` — raw-SQL CHECK/unique results.
* `evidence/alembic_upgrade.log` — migration applied cleanly.

## Integration points (mock first)

This slice has **no** dependency on other tickets. `space_unit` is referenced by
`space_unit_id` only; the real space-unit table is owned by another ticket, so
`space_unit_id` is a plain UUID column here and the router accepts it directly.
Swap in the real foreign key when the space-unit table lands.
