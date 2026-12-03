"""Audit counters used by the acceptance tests.

Both counters are read from rows the stub clients wrote themselves, so the
assertions cannot be satisfied by a hand-written number in the test.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import SaiConsentRegistrationCall, SaiToolCall, SaiUpstreamCall


def count_upstream_calls(session: Session) -> int:
    """Number of calls that actually reached the 招商 AI interface stub."""
    return int(
        session.scalar(
            select(func.count())
            .select_from(SaiUpstreamCall)
            .where(SaiUpstreamCall.deleted_at.is_(None))
        )
        or 0
    )


def count_upstream_calls_by_kind(session: Session, task_kind: str) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(SaiUpstreamCall)
            .where(
                SaiUpstreamCall.task_kind == task_kind,
                SaiUpstreamCall.deleted_at.is_(None),
            )
        )
        or 0
    )


def count_consent_registration_calls(session: Session) -> int:
    """Number of consent-registration calls. The tools never make one."""
    return int(
        session.scalar(
            select(func.count())
            .select_from(SaiConsentRegistrationCall)
            .where(SaiConsentRegistrationCall.deleted_at.is_(None))
        )
        or 0
    )


def count_tool_calls(session: Session, *, tool_name: str | None = None) -> int:
    stmt = select(func.count()).select_from(SaiToolCall).where(SaiToolCall.deleted_at.is_(None))
    if tool_name is not None:
        stmt = stmt.where(SaiToolCall.tool_name == tool_name)
    return int(session.scalar(stmt) or 0)
