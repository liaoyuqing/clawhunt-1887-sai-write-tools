"""Test fixtures: a throwaway SQLite database seeded with fictional data."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("SAI_WRITE_USE_STUBS", "true")
os.environ.setdefault("APP_ENV", "test")
# Production default is signed (fail-closed). The fixture users carry unsigned
# x-iam-* headers, so the suite opts in to trusted_gateway explicitly instead of
# relying on a permissive default. Assertions are unchanged.
os.environ.setdefault("IAM_MODE", "trusted_gateway")

from app import db as db_module  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import create_all  # noqa: E402
from app.seed import (  # noqa: E402
    LEAD_NOVA,
    LEAD_ORBIT,
    LEAD_PINE,
    MANAGER,
    ORG_ID,
    SALES_1,
    SALES_2,
    SALES_3,
    SITE_A,
    SITE_B,
    VISIT_ORBIT,
    VISIT_PINE_NO_CONSENT,
    VISIT_PINE_WITH_CONSENT,
    seed,
)


@pytest.fixture(scope="session")
def database_url(tmp_path_factory) -> str:
    path = tmp_path_factory.mktemp("db") / "test.db"
    return "sqlite:///" + str(path)


@pytest.fixture(scope="session")
def settings(database_url) -> Settings:
    return Settings(database_url=database_url, use_stubs=True, result_char_budget=3000)


@pytest.fixture(scope="session", autouse=True)
def _prepare_database(settings):
    db_module._engine = None
    db_module._factory = None
    db_module.configure(settings)
    create_all()
    with db_module.session_scope() as session:
        seed(session)
    yield
    db_module._engine = None
    db_module._factory = None


@pytest.fixture()
def session(settings):
    factory = db_module.get_factory()
    s = factory()
    try:
        yield s
        s.commit()
    finally:
        s.close()


@pytest.fixture()
def client(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def ids():
    return {
        "org_id": ORG_ID,
        "site_a": SITE_A,
        "site_b": SITE_B,
        "sales1": SALES_1,
        "sales2": SALES_2,
        "sales3": SALES_3,
        "manager": MANAGER,
        "lead_nova": LEAD_NOVA,
        "lead_orbit": LEAD_ORBIT,
        "lead_pine": LEAD_PINE,
        "visit_with_consent": VISIT_PINE_WITH_CONSENT,
        "visit_no_consent": VISIT_PINE_NO_CONSENT,
        "visit_orbit": VISIT_ORBIT,
    }


@pytest.fixture(autouse=True)
def _clean_audit_rows(session):
    """Each test starts with no tool call, no upstream call, no task row."""
    from sqlalchemy import delete

    from app.models import (
        SaiConsentRegistrationCall,
        SaiTask,
        SaiToolCall,
        SaiUpstreamCall,
    )

    for model in (SaiToolCall, SaiUpstreamCall, SaiTask, SaiConsentRegistrationCall):
        session.execute(delete(model))
    session.commit()
