"""Edit-permission checks for CRM objects (S2-IAM data scope stub).

The assistant tools act on a lead or a visit, so before any tool call the
current user must be allowed to EDIT that object. The rule implemented here:

* the object must live in the caller organisation;
* the caller must be able to see the object site (own site, or a managed site
  for a manager);
* the caller needs an explicit edit grant for that object, unless the caller
  is an org administrator (blanket edit inside their own organisation).

Reading the grant table is read-only: the tools never create a grant.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .iam import ROLE_ORG_ADMIN, Identity
from .models import ObjectEditor


def has_edit_permission(
    session: Session,
    identity: Identity,
    *,
    object_type: str,
    object_id: uuid.UUID,
    org_id: uuid.UUID,
    site_id: uuid.UUID,
) -> bool:
    """True when the caller may edit the given CRM object."""
    if org_id != identity.org_id:
        return False
    if not identity.can_see_site(site_id):
        return False
    if identity.role == ROLE_ORG_ADMIN:
        return True
    row = session.scalar(
        select(ObjectEditor.id).where(
            ObjectEditor.object_type == object_type,
            ObjectEditor.object_id == object_id,
            ObjectEditor.user_id == identity.user_id,
            ObjectEditor.deleted_at.is_(None),
        )
    )
    return row is not None
