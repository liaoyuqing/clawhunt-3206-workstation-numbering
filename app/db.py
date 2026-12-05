"""Database bootstrap helpers (engine / session factory)."""
from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

#: Default points at a local file database so the test-suite runs with no
#: external service. Production wires PostgreSQL 16 through DATABASE_URL.
DEFAULT_URL = "sqlite+pysqlite:///./workstation.db"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def make_engine(url: str | None = None, **kwargs):
    target = url or database_url()
    connect_args = {}
    if target.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(target, connect_args=connect_args, **kwargs)


def make_session_factory(engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
