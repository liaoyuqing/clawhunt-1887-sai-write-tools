"""Engine and session plumbing.

Local development and the test suite use SQLite; PostgreSQL 16 is the
production target and is reached purely through DATABASE_URL. No engine is
created at import time so tests can point the factory at a temporary file.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import Settings


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
_factory: sessionmaker | None = None


def configure(settings: Settings) -> Engine:
    """(Re)build the process-wide engine for the given settings."""
    global _engine, _factory
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if settings.database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    _engine = create_engine(settings.database_url, **kwargs)
    _factory = sessionmaker(bind=_engine, expire_on_commit=False, future=True)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        configure(Settings.from_env())
    assert _engine is not None
    return _engine


def get_factory() -> sessionmaker:
    if _factory is None:
        configure(Settings.from_env())
    assert _factory is not None
    return _factory


def create_all() -> None:
    from . import models  # noqa: F401  (registers mappers)

    Base.metadata.create_all(get_engine())


@contextmanager
def session_scope() -> Iterator[Session]:
    session = get_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    session = get_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
