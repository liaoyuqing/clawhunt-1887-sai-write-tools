"""S2-CRM consent-registration interface stub.

The assistant tools must never register recording consent on the user behalf:
when consent is missing they return CONSENT_REQUIRED and ask the user to
register it first. This client therefore exists only so the audit table
sai_consent_registration_call can be asserted to stay empty, and so the
README can name the exact endpoint a future human-facing flow would use.

The single method is intentionally not called from any tool code path.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..config import Settings
from ..models import SaiConsentRegistrationCall

ENDPOINT_CONSENT_REGISTER = "/visits/{visit_id}/recording-consent"


class ConsentRegistrationClient:
    """Stub for the consent-registration endpoint. Not used by the tools."""

    def __init__(self, session: Session, settings: Settings):
        self.session = session
        self.settings = settings

    def register_recording_consent(
        self,
        *,
        visit_id: uuid.UUID,
        org_id: uuid.UUID,
        site_id: uuid.UUID,
        registered_by: uuid.UUID,
    ) -> dict:
        """Register consent. Called by a human-facing flow only, never by a tool."""
        self.session.add(
            SaiConsentRegistrationCall(
                visit_id=visit_id,
                outcome="registered",
                org_id=org_id,
                site_id=site_id,
                created_by=registered_by,
            )
        )
        self.session.flush()
        return {"visit_id": str(visit_id), "status": "registered"}


def count_consent_registration_calls(session: Session) -> int:
    """Number of consent-registration calls recorded so far."""
    from sqlalchemy import func, select

    from ..models import SaiConsentRegistrationCall as Model

    return int(
        session.scalar(
            select(func.count())
            .select_from(Model)
            .where(Model.deleted_at.is_(None))
        )
        or 0
    )
