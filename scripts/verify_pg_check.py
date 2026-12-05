"""Storage-layer proof: the PostgreSQL CHECK rejects a bad code even in raw SQL.

Run against a live PostgreSQL 16 database after the Alembic migration:

    python scripts/verify_pg_check.py

It prints PASS/FAIL lines and exits non-zero on the first unexpected result.
"""
from __future__ import annotations

import os
import sys
import uuid

import psycopg


def main() -> int:
    url = os.environ.get("RAW_PG_DSN")
    if not url:
        print("RAW_PG_DSN is not set; nothing to check (SQLite suites still run).")
        return 0

    options = os.environ.get("RAW_PG_OPTIONS") or None
    schema = os.environ.get("RAW_PG_SCHEMA") or None
    conn = psycopg.connect(url, connect_timeout=15, options=options)
    conn.autocommit = True
    cur = conn.cursor()
    if schema:
        cur.execute("SET search_path TO " + schema)

    site = str(uuid.uuid4())
    org = str(uuid.uuid4())
    unit = str(uuid.uuid4())

    def insert(code):
        cur.execute(
            "INSERT INTO workstation (id, org_id, site_id, space_unit_id, code, floor_no, unit_code, seq, status)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'available')",
            (str(uuid.uuid4()), org, site, unit, code, 3, "A01", 7),
        )

    failures = 0

    # 1. valid code inserts fine
    try:
        insert("3F-A01-07")
        print("PASS valid code accepted by storage layer")
    except Exception as exc:  # noqa: BLE001
        failures += 1
        print("FAIL valid code rejected:", exc)

    # 2. bad format is rejected by the CHECK constraint
    for bad in ["3F-A01-7", "3f-a01-08", "03F-A01-09", "3F-A1-10"]:
        try:
            insert(bad)
            failures += 1
            print("FAIL bad code slipped through:", bad)
        except psycopg.errors.CheckViolation:
            print("PASS storage layer rejected bad code:", bad)

    # 3. duplicate live code is rejected by the partial unique index
    try:
        insert("3F-A01-07")
        failures += 1
        print("FAIL duplicate live code accepted")
    except psycopg.errors.UniqueViolation:
        print("PASS storage layer rejected duplicate live code")

    cur.execute("DELETE FROM workstation WHERE site_id = %s", (site,))
    conn.close()
    print("RESULT:", "FAIL" if failures else "OK")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
