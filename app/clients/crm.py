"""S2-CRM interface stub.

The assistant reads CRM objects and the recording-consent registry:

* GET {CRM_BASE_URL}/leads/{id}
* GET {CRM_BASE_URL}/visits/{id}
* GET {CRM_BASE_URL}/visits/{id}/recording-consent

The stub reads the local tables and applies the same shape the real service
returns. It never writes back to the CRM: there is no write method on this
client at all, which is what keeps the "no CRM write-back" contract testable.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..errors import NotFound
from ..models import Lead, RecordingConsent, Visit


@dataclass
class CrmVisit:
    visit_id: uuid.UUID
    lead_id: uuid.UUID
    title: str
    owner_user_id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID


@dataclass
class CrmConsent:
    visit_id: uuid.UUID
    consent_type: str
    status: str
    registered_at: str


class CrmClient:
    def __init__(self, session: Session, settings: Settings):
        self.session = session
        self.settings = settings

    def fetch_lead(self, lead_id: uuid.UUID) -> Lead:
        row = self.session.scalar(
            select(Lead).where(Lead.id == lead_id, Lead.deleted_at.is_(None))
        )
        if row is None:
            raise NotFound("线索不存在或已删除", details={"lead_id": str(lead_id)})
        return row

    def fetch_visit(self, visit_id: uuid.UUID) -> CrmVisit:
        row = self.session.scalar(
            select(Visit).where(Visit.id == visit_id, Visit.deleted_at.is_(None))
        )
        if row is None:
            raise NotFound("拜访不存在或已删除", details={"visit_id": str(visit_id)})
        return CrmVisit(
            visit_id=row.id,
            lead_id=row.lead_id,
            title=row.title,
            owner_user_id=row.owner_user_id,
            org_id=row.org_id,
            site_id=row.site_id,
        )

    def fetch_recording_consent(self, visit_id: uuid.UUID) -> CrmConsent | None:
        """Read the consent registry. Read-only by construction."""
        row = self.session.scalar(
            select(RecordingConsent)
            .where(
                RecordingConsent.visit_id == visit_id,
                RecordingConsent.consent_type == "recording",
                RecordingConsent.status == "registered",
                RecordingConsent.deleted_at.is_(None),
            )
            .order_by(RecordingConsent.registered_at.desc())
            .limit(1)
        )
        if row is None:
            return None
        return CrmConsent(
            visit_id=row.visit_id,
            consent_type=row.consent_type,
            status=row.status,
            registered_at=row.registered_at.isoformat(),
        )
