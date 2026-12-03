"""Fictional seed data.

Everything here is invented: the org, the sites, the users, the leads and the
visits. No real company or person is referenced.

The seed deliberately covers the four situations the assistant tools must
handle:

* a lead the caller may edit;
* a lead the caller may NOT edit (no edit grant);
* a visit WITH a registered recording consent;
* a visit WITHOUT a registered recording consent.
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy.orm import Session

from .models import Lead, ObjectEditor, RecordingConsent, Visit

ORG_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
SITE_A = uuid.UUID("22222222-2222-4222-8222-222222222221")
SITE_B = uuid.UUID("22222222-2222-4222-8222-222222222222")

SALES_1 = uuid.UUID("33333333-3333-4333-8333-333333333331")
SALES_2 = uuid.UUID("33333333-3333-4333-8333-333333333332")
SALES_3 = uuid.UUID("33333333-3333-4333-8333-333333333333")
MANAGER = uuid.UUID("33333333-3333-4333-8333-333333333339")

LEAD_NOVA = uuid.UUID("44444444-4444-4444-8444-444444444441")
LEAD_ORBIT = uuid.UUID("44444444-4444-4444-8444-444444444442")
LEAD_PINE = uuid.UUID("44444444-4444-4444-8444-444444444443")

VISIT_PINE_WITH_CONSENT = uuid.UUID("55555555-5555-4555-8555-555555555551")
VISIT_PINE_NO_CONSENT = uuid.UUID("55555555-5555-4555-8555-555555555552")
VISIT_ORBIT = uuid.UUID("55555555-5555-4555-8555-555555555553")


def seed(session: Session) -> dict:
    """Insert the fictional rows. Idempotent on the primary keys."""
    now = dt.datetime.now(tz=dt.UTC)

    leads = [
        Lead(
            id=LEAD_NOVA,
            org_id=ORG_ID,
            site_id=SITE_A,
            company_name="示例科技有限公司",
            grade="A",
            stage="visiting",
            owner_user_id=SALES_1,
            next_action="安排下周场地参观",
            created_at=now,
            created_by=SALES_1,
        ),
        Lead(
            id=LEAD_ORBIT,
            org_id=ORG_ID,
            site_id=SITE_A,
            company_name="环轨数据股份",
            grade="B",
            stage="new",
            owner_user_id=SALES_1,
            next_action="首次电话沟通",
            created_at=now,
            created_by=SALES_1,
        ),
        Lead(
            id=LEAD_PINE,
            org_id=ORG_ID,
            site_id=SITE_B,
            company_name="松间文化传播",
            grade="C",
            stage="negotiating",
            owner_user_id=SALES_2,
            next_action="确认工位数量",
            created_at=now,
            created_by=SALES_2,
        ),
    ]
    for lead in leads:
        session.merge(lead)

    visits = [
        Visit(
            id=VISIT_PINE_WITH_CONSENT,
            org_id=ORG_ID,
            site_id=SITE_A,
            lead_id=LEAD_NOVA,
            title="示例科技 场地参观",
            visited_at=now,
            owner_user_id=SALES_1,
            created_at=now,
            created_by=SALES_1,
        ),
        Visit(
            id=VISIT_PINE_NO_CONSENT,
            org_id=ORG_ID,
            site_id=SITE_A,
            lead_id=LEAD_NOVA,
            title="示例科技 二次沟通",
            visited_at=now,
            owner_user_id=SALES_1,
            created_at=now,
            created_by=SALES_1,
        ),
        Visit(
            id=VISIT_ORBIT,
            org_id=ORG_ID,
            site_id=SITE_A,
            lead_id=LEAD_ORBIT,
            title="环轨数据 需求访谈",
            visited_at=now,
            owner_user_id=SALES_1,
            created_at=now,
            created_by=SALES_1,
        ),
    ]
    for visit in visits:
        session.merge(visit)

    # Edit grants: SALES_1 may edit lead NOVA and visit WITHD-CONSENT;
    # SALES_1 may NOT edit lead PINE (owned by SALES_2 at another site).
    editors = [
        ObjectEditor(
            id=uuid.UUID("66666666-6666-4666-8666-666666666661"),
            org_id=ORG_ID,
            site_id=SITE_A,
            object_type="lead",
            object_id=LEAD_NOVA,
            user_id=SALES_1,
            created_at=now,
            created_by=SALES_1,
        ),
        ObjectEditor(
            id=uuid.UUID("66666666-6666-4666-8666-666666666662"),
            org_id=ORG_ID,
            site_id=SITE_A,
            object_type="lead",
            object_id=LEAD_ORBIT,
            user_id=SALES_1,
            created_at=now,
            created_by=SALES_1,
        ),
        ObjectEditor(
            id=uuid.UUID("66666666-6666-4666-8666-666666666663"),
            org_id=ORG_ID,
            site_id=SITE_A,
            object_type="visit",
            object_id=VISIT_PINE_WITH_CONSENT,
            user_id=SALES_1,
            created_at=now,
            created_by=SALES_1,
        ),
        ObjectEditor(
            id=uuid.UUID("66666666-6666-4666-8666-666666666664"),
            org_id=ORG_ID,
            site_id=SITE_A,
            object_type="visit",
            object_id=VISIT_ORBIT,
            user_id=SALES_1,
            created_at=now,
            created_by=SALES_1,
        ),
        ObjectEditor(
            id=uuid.UUID("66666666-6666-4666-8666-666666666665"),
            org_id=ORG_ID,
            site_id=SITE_A,
            object_type="visit",
            object_id=VISIT_PINE_NO_CONSENT,
            user_id=SALES_1,
            created_at=now,
            created_by=SALES_1,
        ),
    ]
    for editor in editors:
        session.merge(editor)

    consents = [
        RecordingConsent(
            id=uuid.UUID("77777777-7777-4777-8777-777777777771"),
            org_id=ORG_ID,
            site_id=SITE_A,
            visit_id=VISIT_PINE_WITH_CONSENT,
            consent_type="recording",
            status="registered",
            registered_by=SALES_1,
            registered_at=now,
            created_at=now,
            created_by=SALES_1,
        ),
    ]
    for consent in consents:
        session.merge(consent)

    session.flush()
    return {
        "org_id": str(ORG_ID),
        "leads": len(leads),
        "visits": len(visits),
        "edit_grants": len(editors),
        "consents": len(consents),
    }


if __name__ == "__main__":  # pragma: no cover - manual seeding
    from .db import create_all, session_scope

    create_all()
    with session_scope() as session:
        info = seed(session)
    print("seeded " + " ".join(f"{k}={v}" for k, v in info.items()))
