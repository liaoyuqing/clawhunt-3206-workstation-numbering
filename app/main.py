"""Application factory wiring the DB session into the router."""
from __future__ import annotations

from fastapi import FastAPI

from app import api
from app.db import make_engine, make_session_factory
from app.models import Base


def create_app(app_engine=None) -> FastAPI:
    engine = app_engine or make_engine()
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)

    app = FastAPI(title="Member Space - Workstations", version="1.0.0")

    def _session():
        session = factory()
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[api.get_session] = _session
    app.include_router(api.router)
    app.state.engine = engine
    app.state.session_factory = factory
    return app


app = create_app()
