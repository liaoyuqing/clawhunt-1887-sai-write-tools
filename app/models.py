"""SQLAlchemy 2 mapped models.

Every business table carries the platform-wide column set: id(UUID), org_id,
site_id, created_at, created_by, updated_at, deleted_at (soft delete). Rows are
never physically removed by application code.

Table roles:
* crm_lead / crm_visit: the CRM objects the assistant is allowed to act on.
* crm_object_editor: explicit edit permission per object (S2-IAM data scope).
* crm_recording_consent: the recording-consent registry owned by the CRM.
  The assistant tools only ever READ it; they never write a consent row.
* sai_task: the 招商 AI task registry (one row per task, mirrored from S5-SAI).
* sai_tool_call: audit trail of every assistant tool invocation, including the
  pending confirmation card and its outcome.
* sai_upstream_call: every call that actually reached the 招商 AI interface
  stub. The counter behind acceptance criterion 1 is read from this table.
* sai_consent_registration_call: every call to the consent-registration
  interface. The assistant tools never call it, so this table stays empty;
  acceptance criterion 2 asserts exactly that.
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .types import UTCDateTime, utcnow

OBJECT_LEAD = "lead"
OBJECT_VISIT = "visit"

TASK_IN_PROGRESS = "in_progress"
TASK_SUCCEEDED = "succeeded"
TASK_FAILED = "failed"
TASK_CANCELLED = "cancelled"


class Lead(Base):
    __tablename__ = "crm_lead"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    company_name: Mapped[str] = mapped_column(String(120), nullable=False)
    grade: Mapped[str] = mapped_column(String(1), nullable=False, default="C")
    stage: Mapped[str] = mapped_column(String(32), nullable=False, default="new")
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    next_action: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)

    __table_args__ = (Index("ix_lead_org_site", "org_id", "site_id"),)


class Visit(Base):
    """A business visit (拜访) that the assistant can draft minutes for."""

    __tablename__ = "crm_visit"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    lead_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("crm_lead.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    visited_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)

    __table_args__ = (Index("ix_visit_lead", "lead_id"),)


class ObjectEditor(Base):
    """Explicit edit permission for a CRM object (S2-IAM data scope stub)."""

    __tablename__ = "crm_object_editor"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    object_type: Mapped[str] = mapped_column(String(16), nullable=False)
    object_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("object_type", "object_id", "user_id", name="uq_object_editor"),
        Index("ix_object_editor_user", "user_id"),
    )


class RecordingConsent(Base):
    """Recording-consent registry owned by the CRM.

    The assistant tools read this table to decide whether source=recording is
    allowed. They never insert, update or delete a row here, and they never
    call the consent-registration interface on the user behalf.
    """

    __tablename__ = "crm_recording_consent"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    visit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("crm_visit.id"), nullable=False)
    consent_type: Mapped[str] = mapped_column(String(24), nullable=False, default="recording")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="registered")
    registered_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    registered_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime, default=utcnow, nullable=False
    )
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)

    __table_args__ = (Index("ix_consent_visit_type", "visit_id", "consent_type"),)


class SaiTask(Base):
    """A 招商 AI task (line 初判 / visit minutes draft).

    One row per task. The stub creates it; a second request for the same
    object returns the existing in-progress row instead of creating a new one.
    """

    __tablename__ = "sai_task"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    task_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    object_type: Mapped[str] = mapped_column(String(16), nullable=False)
    object_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="recording")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=TASK_IN_PROGRESS)
    requested_by: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)

    __table_args__ = (
        Index("ix_task_object_status", "object_type", "object_id", "status"),
    )


class SaiToolCall(Base):
    """Audit trail of one assistant tool invocation.

    A call moves through: proposed -> awaiting_confirmation -> confirmed (the
    招商 AI interface is called here) or declined / rejected.
    """

    __tablename__ = "sai_tool_call"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    call_id: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(24), nullable=False)
    outcome: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    object_type: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    object_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    arguments_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    task_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)

    __table_args__ = (Index("ix_tool_call_user", "user_id"),)


class SaiUpstreamCall(Base):
    """One row per call that reached the 招商 AI interface stub."""

    __tablename__ = "sai_upstream_call"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    endpoint: Mapped[str] = mapped_column(String(80), nullable=False)
    task_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    object_type: Mapped[str] = mapped_column(String(16), nullable=False)
    object_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    requested_by: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)


class SaiConsentRegistrationCall(Base):
    """One row per call to the consent-registration interface.

    The assistant tools never call that interface, so this table stays empty
    in normal operation; acceptance criterion 2 asserts the count is 0.
    """

    __tablename__ = "sai_consent_registration_call"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    visit_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    outcome: Mapped[str] = mapped_column(String(48), nullable=False, default="")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
