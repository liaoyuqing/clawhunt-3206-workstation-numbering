"""Shared pytest fixtures.

By default the suite runs on a throwaway SQLite file so it needs no external
service. Set TEST_DATABASE_URL to a PostgreSQL 16 URL to run the very same
tests against the production engine (the DB-level CHECK and partial unique
index are then exercised for real).
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base


@pytest.fixture(scope="session")
def engine(tmp_path_factory):
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        eng = create_engine(url, future=True)
        Base.metadata.drop_all(eng)
        Base.metadata.create_all(eng)
        yield eng
        Base.metadata.drop_all(eng)
        eng.dispose()
        return

    db_file = tmp_path_factory.mktemp("db") / "test_workstation.db"
    eng = create_engine(
        "sqlite+pysqlite:///" + str(db_file),
        future=True,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine):
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    sess = factory()
    try:
        yield sess
    finally:
        sess.close()


@pytest.fixture()
def ids():
    return {
        "org_id": uuid.uuid4(),
        "site_id": uuid.uuid4(),
        "space_unit_id": uuid.uuid4(),
    }
