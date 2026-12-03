"""AC3: an in-progress task for the same object is reused, not duplicated."""

from __future__ import annotations

from sqlalchemy import func, select

from app.audit import count_upstream_calls
from app.models import SaiTask
from tests.helpers import SALES_HEADERS  # noqa: E402

LEAD = "/api/v1/tools/sai_start_lead_assess"
VISIT = "/api/v1/tools/sai_start_visit_minutes"


def _task_count(session, object_type: str, object_id: str) -> int:
    import uuid

    return int(
        session.scalar(
            select(func.count())
            .select_from(SaiTask)
            .where(
                SaiTask.object_type == object_type,
                SaiTask.object_id == uuid.UUID(object_id),
                SaiTask.deleted_at.is_(None),
            )
        )
        or 0
    )


def test_second_request_returns_the_original_task_id(client, session, ids):
    body = {"lead_id": str(ids["lead_nova"])}

    first = client.post(LEAD + "/propose", json=body, headers=SALES_HEADERS).json()
    confirmed = client.post(
        LEAD + "/confirm", json={"call_id": first["call_id"]}, headers=SALES_HEADERS
    ).json()
    original_task_id = confirmed["task_id"]
    assert original_task_id

    # The same lead is asked again: the assistant proposes, the user confirms,
    # and the service must hand back the task that is already running.
    second = client.post(LEAD + "/propose", json=body, headers=SALES_HEADERS).json()
    assert second["reused_existing_task"] is True
    assert second["task_id"] == original_task_id
    assert second["task_created"] is False
    assert second["upstream_called"] is False

    assert _task_count(session, "lead", str(ids["lead_nova"])) == 1
    assert count_upstream_calls(session) == 1


def test_existing_task_is_detected_in_the_confirm_phase_too(client, session, ids):
    """A task that appears between propose and confirm is still not duplicated.

    The propose phase issues a confirmation card while no task exists; a task
    then starts (simulating a colleague or another tab). When the user confirms
    the stale card, the confirm phase must detect the running task and hand back
    its task_id instead of creating a second one.
    """

    from app.models import SaiTask

    body = {"lead_id": str(ids["lead_orbit"])}
    proposed = client.post(LEAD + "/propose", json=body, headers=SALES_HEADERS).json()
    assert proposed["status"] == "confirmation_required"

    # A running task for the same lead appears after the card was issued.
    running = SaiTask(
        task_id="sai-running-existing",
        task_kind="lead_assessment",
        object_type="lead",
        object_id=ids["lead_orbit"],
        source="recording",
        status="in_progress",
        requested_by=ids["sales1"],
        org_id=ids["org_id"],
        site_id=ids["site_a"],
        created_by=ids["sales1"],
    )
    session.add(running)
    session.commit()

    confirmed = client.post(
        LEAD + "/confirm", json={"call_id": proposed["call_id"]}, headers=SALES_HEADERS
    ).json()

    assert confirmed["task_id"] == "sai-running-existing"
    assert confirmed["reused_existing_task"] is True
    assert confirmed["upstream_called"] is False
    assert _task_count(session, "lead", str(ids["lead_orbit"])) == 1
    assert count_upstream_calls(session) == 0


def test_visit_minutes_reuses_the_running_task(client, session, ids):
    body = {
        "visit_id": str(ids["visit_with_consent"]),
        "source": "recording",
    }
    first = client.post(VISIT + "/propose", json=body, headers=SALES_HEADERS).json()
    confirmed = client.post(
        VISIT + "/confirm", json={"call_id": first["call_id"]}, headers=SALES_HEADERS
    ).json()
    original = confirmed["task_id"]

    again = client.post(VISIT + "/propose", json=body, headers=SALES_HEADERS).json()
    assert again["task_id"] == original
    assert again["reused_existing_task"] is True
    assert _task_count(session, "visit", str(ids["visit_with_consent"])) == 1
    assert count_upstream_calls(session) == 1
