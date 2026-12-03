"""AC2: without a registered recording consent the tool returns CONSENT_REQUIRED

and no consent-registration request is sent.

The consent-registration counter is read from the
sai_consent_registration_call table; the tools contain no code path that
writes to it, so the count must stay 0.
"""

from __future__ import annotations

from app.audit import count_consent_registration_calls, count_upstream_calls
from app.clients.consent import count_consent_registration_calls as client_counter
from tests.helpers import SALES_HEADERS  # noqa: E402

VISIT = "/api/v1/tools/sai_start_visit_minutes"


def test_recording_without_consent_returns_consent_required(client, session, ids):
    body = {"visit_id": str(ids["visit_no_consent"]), "source": "recording"}
    response = client.post(VISIT + "/propose", json=body, headers=SALES_HEADERS)

    assert response.status_code == 409
    payload = response.json()
    assert payload["error"]["code"] == "CONSENT_REQUIRED"
    assert payload["error"]["field"] == "source"
    assert payload["error"]["consent_registration_called"] is False
    assert payload["error"]["consent_type"] == "recording"
    assert "登记录音同意" in payload["error"]["message"]

    # No consent registration request was sent and the 招商 AI interface was
    # never reached.
    assert count_consent_registration_calls(session) == 0
    assert client_counter(session) == 0
    assert count_upstream_calls(session) == 0


def test_consent_required_blocks_the_confirm_phase_too(client, session, ids):
    """Even a confirmed call cannot slip past a missing consent."""
    body = {"visit_id": str(ids["visit_no_consent"]), "source": "recording"}
    proposed = client.post(VISIT + "/propose", json=body, headers=SALES_HEADERS)
    assert proposed.status_code == 409

    # No call_id was ever issued, so there is nothing to confirm.
    confirmed = client.post(
        VISIT + "/confirm", json={"call_id": "call-does-not-exist"}, headers=SALES_HEADERS
    )
    assert confirmed.status_code == 422
    assert count_consent_registration_calls(session) == 0
    assert count_upstream_calls(session) == 0


def test_consent_missing_does_not_block_the_notes_source(client, session, ids):
    """source=notes does not need a recording consent."""
    body = {
        "visit_id": str(ids["visit_no_consent"]),
        "source": "notes",
        "notes_text": "客户关心工位单价与合同周期，希望先看两套报价方案。",
    }
    response = client.post(VISIT + "/propose", json=body, headers=SALES_HEADERS)
    assert response.status_code == 200
    assert response.json()["status"] == "confirmation_required"
    assert count_consent_registration_calls(session) == 0


def test_registered_consent_lets_the_recording_source_through(client, session, ids):
    """The visit WITH a registered consent proposes normally."""
    body = {"visit_id": str(ids["visit_with_consent"]), "source": "recording"}
    response = client.post(VISIT + "/propose", json=body, headers=SALES_HEADERS)
    assert response.status_code == 200
    assert response.json()["status"] == "confirmation_required"


def test_tools_module_contains_no_consent_registration_call():
    """Static guard: the tool layer must not be able to register consent."""
    import pathlib

    import app.tools

    root = pathlib.Path(app.tools.__file__).parent
    for path in root.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "register_recording_consent" not in text, path.name
        assert "ConsentRegistrationClient" not in text, path.name
