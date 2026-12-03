"""AC1: the 招商 AI interface stub is called 0 times before confirmation, 1 time after.

The counter is read from the sai_upstream_call table the stub client writes
itself, so it cannot be satisfied by a hand-written number in the test.
"""

from __future__ import annotations

from app.audit import count_upstream_calls
from tests.helpers import SALES_HEADERS  # noqa: E402

LEAD = "/api/v1/tools/sai_start_lead_assess"
VISIT = "/api/v1/tools/sai_start_visit_minutes"


def test_lead_assess_upstream_call_count_is_0_before_and_1_after(client, session, ids):
    body = {"lead_id": str(ids["lead_nova"])}
    before = count_upstream_calls(session)
    assert before == 0

    proposed = client.post(LEAD + "/propose", json=body, headers=SALES_HEADERS)
    assert proposed.status_code == 200
    payload = proposed.json()
    assert payload["status"] == "confirmation_required"
    assert payload["needs_confirmation"] is True
    assert payload["upstream_called"] is False
    assert payload["confirmation_card"]["upstream_called"] is False
    assert payload["task_id"] is None if "task_id" in payload else True

    # The propose phase must not have reached the 招商 AI interface.
    assert count_upstream_calls(session) == 0

    confirmed = client.post(
        LEAD + "/confirm", json={"call_id": payload["call_id"]}, headers=SALES_HEADERS
    )
    assert confirmed.status_code == 200
    confirmed_payload = confirmed.json()
    assert confirmed_payload["status"] == "ok"
    assert confirmed_payload["upstream_called"] is True
    assert confirmed_payload["task_id"]
    assert confirmed_payload["review_progress_card"]["message"] == (
        "草稿生成后进入你的复核队列，确认后才会写入 CRM"
    )

    assert count_upstream_calls(session) == 1


def test_visit_minutes_upstream_call_count_is_0_before_and_1_after(client, session, ids):
    body = {
        "visit_id": str(ids["visit_with_consent"]),
        "source": "notes",
        "notes_text": "客户希望 40 人团队工位，需要独立会议室与访客停车位。",
    }
    assert count_upstream_calls(session) == 0

    proposed = client.post(VISIT + "/propose", json=body, headers=SALES_HEADERS)
    assert proposed.status_code == 200
    payload = proposed.json()
    assert payload["status"] == "confirmation_required"
    assert count_upstream_calls(session) == 0

    confirmed = client.post(
        VISIT + "/confirm", json={"call_id": payload["call_id"]}, headers=SALES_HEADERS
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["task_id"]
    assert count_upstream_calls(session) == 1


def test_declined_call_never_reaches_upstream(client, session, ids):
    """A refused confirmation is a negative scenario: no upstream call."""
    body = {"lead_id": str(ids["lead_nova"])}
    proposed = client.post(LEAD + "/propose", json=body, headers=SALES_HEADERS)
    call_id = proposed.json()["call_id"]

    declined = client.post(LEAD + "/decline", json={"call_id": call_id}, headers=SALES_HEADERS)
    assert declined.status_code == 200
    assert declined.json()["status"] == "declined"
    assert declined.json()["upstream_called"] is False
    assert declined.json()["task_id"] is None

    assert count_upstream_calls(session) == 0


def test_confirm_without_call_id_is_rejected(client, session):
    """The upstream interface is not reachable without a confirmation card."""
    response = client.post(LEAD + "/confirm", json={}, headers=SALES_HEADERS)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_argument"
    assert count_upstream_calls(session) == 0
