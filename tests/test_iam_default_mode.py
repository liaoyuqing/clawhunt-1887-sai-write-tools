"""The identity default must fail closed.

Signed mode is the production default: without IAM_MODE the app refuses any
request whose x-iam-* headers are not signed, so a bypassed or misconfigured
gateway can no longer let a client self-report org_admin. trusted_gateway stays
available, but only as an explicit, development-only opt-in.
"""

from __future__ import annotations

import time

from app.iam import MODE_SIGNED, mode_from_env, sign
from tests.helpers import SALES_HEADERS

LEAD = "/api/v1/tools/sai_start_lead_assess"
SECRET = "unit-test-identity-secret"


def _signed(headers: dict, *, secret: str = SECRET, timestamp: str | None = None) -> dict:
    ts = timestamp or str(int(time.time()))
    signed = dict(headers)
    signed["x-iam-timestamp"] = ts
    signed["x-iam-signature"] = sign(headers, ts, secret)
    return signed


def _propose(client, lead_id, headers):
    return client.post(LEAD + "/propose", json={"lead_id": str(lead_id)}, headers=headers)


def test_default_mode_is_signed_without_any_configuration(monkeypatch):
    monkeypatch.delenv("IAM_MODE", raising=False)
    monkeypatch.setenv("APP_ENV", "test")
    assert mode_from_env() == MODE_SIGNED


def test_default_mode_rejects_unsigned_headers(monkeypatch, client, ids):
    monkeypatch.delenv("IAM_MODE", raising=False)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("IAM_SHARED_SECRET", SECRET)
    resp = client.post(
        LEAD + "/propose", json={"lead_id": str(ids["lead_nova"])}, headers=SALES_HEADERS
    )
    assert resp.status_code == 401
    error = resp.json()["error"]
    assert error["code"] == "unauthenticated"
    # Refused for the missing signature, not merely for a missing secret.
    assert "x-iam-signature" in error["message"]


def test_default_mode_refuses_a_self_declared_org_admin(monkeypatch, client, ids):
    monkeypatch.delenv("IAM_MODE", raising=False)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("IAM_SHARED_SECRET", SECRET)
    escalated = dict(SALES_HEADERS)
    escalated["x-iam-role"] = "org_admin"
    escalated["x-iam-managed-sites"] = str(ids["site_a"]) + "," + str(ids["site_b"])
    resp = _propose(client, ids["lead_nova"], escalated)
    assert resp.status_code == 401


def test_signed_mode_accepts_a_correctly_signed_request(monkeypatch, client, ids):
    monkeypatch.setenv("IAM_MODE", "signed")
    monkeypatch.setenv("IAM_SHARED_SECRET", SECRET)
    resp = client.post(
        LEAD + "/propose",
        json={"lead_id": str(ids["lead_nova"])},
        headers=_signed(SALES_HEADERS),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmation_required"


def test_signed_mode_rejects_a_forged_signature(monkeypatch, client, ids):
    monkeypatch.setenv("IAM_MODE", "signed")
    monkeypatch.setenv("IAM_SHARED_SECRET", SECRET)
    forged = _signed(SALES_HEADERS)
    forged["x-iam-signature"] = "0" * 64
    resp = client.post(
        LEAD + "/propose", json={"lead_id": str(ids["lead_nova"])}, headers=forged
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthenticated"


def test_signed_mode_rejects_a_signed_request_with_the_wrong_secret(monkeypatch, client, ids):
    monkeypatch.setenv("IAM_MODE", "signed")
    monkeypatch.setenv("IAM_SHARED_SECRET", SECRET)
    resp = client.post(
        LEAD + "/propose",
        json={"lead_id": str(ids["lead_nova"])},
        headers=_signed(SALES_HEADERS, secret="a-different-secret"),
    )
    assert resp.status_code == 401


def test_trusted_gateway_requires_an_explicit_opt_in(monkeypatch, client, ids):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("IAM_SHARED_SECRET", SECRET)
    monkeypatch.delenv("IAM_MODE", raising=False)
    assert _propose(client, ids["lead_nova"], SALES_HEADERS).status_code == 401

    monkeypatch.setenv("IAM_MODE", "trusted_gateway")
    resp = _propose(client, ids["lead_nova"], SALES_HEADERS)
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmation_required"


def test_trusted_gateway_is_refused_outside_development(monkeypatch, client, ids):
    monkeypatch.setenv("IAM_MODE", "trusted_gateway")
    monkeypatch.setenv("APP_ENV", "production")
    resp = _propose(client, ids["lead_nova"], SALES_HEADERS)
    assert resp.status_code == 401
    error = resp.json()["error"]
    assert error["code"] == "unauthenticated"
    assert error["required_mode"] == "signed"
