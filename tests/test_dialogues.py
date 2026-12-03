"""Six fictional assistant dialogues against the two internal_write tools.

Each test drives one short conversation the way the assistant runtime does:
the model PROPOSES a tool call, the user answers the confirmation card, and
only then may the 招商 AI interface be reached. Three dialogues are happy
paths and three are negative scenarios (declined confirmation, no edit
permission, recording without consent). All data is fictional.
"""

from __future__ import annotations

from app.audit import count_consent_registration_calls, count_upstream_calls
from tests.helpers import SALES2_HEADERS, SALES_HEADERS  # noqa: E402

LEAD = "/api/v1/tools/sai_start_lead_assess"
VISIT = "/api/v1/tools/sai_start_visit_minutes"

REVIEW_TEXT = "草稿生成后进入你的复核队列，确认后才会写入 CRM"


def _propose(client, path, body, headers=SALES_HEADERS):
    return client.post(path + "/propose", json=body, headers=headers)


def _confirm(client, path, call_id, headers=SALES_HEADERS):
    return client.post(path + "/confirm", json={"call_id": call_id}, headers=headers)


def test_dialogue_1_lead_assessment_confirmed(client, session, ids):
    """对话一：销售请助手发起线索初判，用户确认后任务创建、进入复核。"""
    body = {"lead_id": str(ids["lead_nova"])}
    card = _propose(client, LEAD, body).json()
    assert card["status"] == "confirmation_required"
    assert card["confirmation_card"]["summary"].strip()
    assert count_upstream_calls(session) == 0

    done = _confirm(client, LEAD, card["call_id"]).json()
    assert done["status"] == "ok"
    assert done["task_id"]
    assert done["review_progress_card"]["message"] == REVIEW_TEXT
    assert done["review_progress_card"]["crm_written"] is False
    assert count_upstream_calls(session) == 1


def test_dialogue_2_visit_minutes_from_notes(client, session, ids):
    """对话二：拜访后用一段手写要点起草纪要，用户确认后创建任务。"""
    body = {
        "visit_id": str(ids["visit_with_consent"]),
        "source": "notes",
        "notes_text": "客户希望 40 人团队工位，需要独立会议室与访客停车位，下周一再看方案。",
    }
    card = _propose(client, VISIT, body).json()
    assert card["status"] == "confirmation_required"
    assert card["confirmation_card"]["arguments"]["notes_text"].startswith("客户希望")
    assert count_upstream_calls(session) == 0

    done = _confirm(client, VISIT, card["call_id"]).json()
    assert done["task_id"]
    assert count_upstream_calls(session) == 1


def test_dialogue_3_visit_minutes_from_recording_with_consent(client, session, ids):
    """对话三：拜访已有录音同意，直接用录音起草纪要。"""
    body = {"visit_id": str(ids["visit_with_consent"]), "source": "recording"}
    card = _propose(client, VISIT, body).json()
    assert card["status"] == "confirmation_required"

    done = _confirm(client, VISIT, card["call_id"]).json()
    assert done["task_id"]
    assert done["review_progress_card"]["quotation_exported"] is False
    assert count_upstream_calls(session) == 1


def test_dialogue_4_user_declines_confirmation(client, session, ids):
    """对话四(负面)：用户拒绝确认，招商 AI 接口一次都不调用。"""
    body = {"lead_id": str(ids["lead_nova"])}
    card = _propose(client, LEAD, body).json()
    declined = client.post(
        LEAD + "/decline", json={"call_id": card["call_id"]}, headers=SALES_HEADERS
    ).json()
    assert declined["status"] == "declined"
    assert declined["task_id"] is None
    assert declined["upstream_called"] is False
    assert count_upstream_calls(session) == 0


def test_dialogue_5_no_edit_permission(client, session, ids):
    """对话五(负面)：用户对线索无编辑权限，被拒绝且不调用招商 AI。"""
    # SALES_2 belongs to another site and holds no edit grant on this lead.
    body = {"lead_id": str(ids["lead_nova"])}
    response = _propose(client, LEAD, body, headers=SALES2_HEADERS)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"
    assert count_upstream_calls(session) == 0


def test_dialogue_6_recording_without_consent(client, session, ids):
    """对话六(负面)：未登记录音同意，返回 CONSENT_REQUIRED，不代登记。"""
    body = {"visit_id": str(ids["visit_no_consent"]), "source": "recording"}
    response = _propose(client, VISIT, body)
    assert response.status_code == 409
    payload = response.json()
    assert payload["error"]["code"] == "CONSENT_REQUIRED"
    assert payload["error"]["consent_registration_called"] is False
    assert count_consent_registration_calls(session) == 0
    assert count_upstream_calls(session) == 0
