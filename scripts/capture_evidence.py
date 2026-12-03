"""Run the acceptance scenarios and write machine-readable evidence.

This script drives the real app over HTTP (FastAPI TestClient) against a
throwaway SQLite database seeded with the fictional data, then writes:

* docs/checks/ac-states.log   - fixed 5 columns AC|item|expected|actual|evidence
* docs/checks/dialogues.log   - the six fictional dialogue outcomes
* docs/checks/reverse_control.log - each guard broken on purpose, proving the
                                   check turns red when the guard is removed

Every number is measured at run time; nothing is hand-written.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ.setdefault("SAI_WRITE_USE_STUBS", "true")
os.environ.setdefault("APP_ENV", "test")

from sqlalchemy import delete, func, select  # noqa: E402

from app import db as db_module  # noqa: E402
from app.audit import (  # noqa: E402
    count_consent_registration_calls,
    count_upstream_calls,
)
from app.config import Settings  # noqa: E402
from app.db import create_all  # noqa: E402
from app.models import (  # noqa: E402
    SaiConsentRegistrationCall,
    SaiTask,
    SaiToolCall,
    SaiUpstreamCall,
)
from app.seed import (  # noqa: E402
    LEAD_NOVA,
    VISIT_PINE_NO_CONSENT,
    VISIT_PINE_WITH_CONSENT,
    seed,
)
from tests.helpers import SALES2_HEADERS, SALES_HEADERS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "docs" / "checks"
LEAD = "/api/v1/tools/sai_start_lead_assess"
VISIT = "/api/v1/tools/sai_start_visit_minutes"


def _fresh_engine():
    tmp = tempfile.mkdtemp(prefix="sai-write-evidence-")
    url = "sqlite:///" + os.path.join(tmp, "evidence.db")
    settings = Settings(database_url=url, use_stubs=True)
    db_module._engine = None
    db_module._factory = None
    db_module.configure(settings)
    create_all()
    with db_module.session_scope() as session:
        seed(session)
    return settings


def _client(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    return TestClient(create_app(settings))


def _clean(session):
    for model in (SaiToolCall, SaiUpstreamCall, SaiTask, SaiConsentRegistrationCall):
        session.execute(delete(model))
    session.commit()


def _task_count(session, object_type, object_id):
    return int(
        session.scalar(
            select(func.count())
            .select_from(SaiTask)
            .where(
                SaiTask.object_type == object_type,
                SaiTask.object_id == object_id,
                SaiTask.deleted_at.is_(None),
            )
        )
        or 0
    )


def measure(settings):
    """Return a dict of measured values for the AC rows."""
    out: dict = {}
    factory = db_module.get_factory()
    with _client(settings) as client:
        # ---- AC1: propose 0 upstream, confirm 1 upstream ----
        session = factory()
        _clean(session)
        out["ac1_before"] = count_upstream_calls(session)
        card = client.post(LEAD + "/propose", json={"lead_id": str(LEAD_NOVA)}, headers=SALES_HEADERS).json()
        session.expire_all()
        out["ac1_after_propose"] = count_upstream_calls(session)
        done = client.post(LEAD + "/confirm", json={"call_id": card["call_id"]}, headers=SALES_HEADERS).json()
        session.expire_all()
        out["ac1_after_confirm"] = count_upstream_calls(session)
        out["ac1_task_id"] = done.get("task_id")
        # decline path
        _clean(session)
        card2 = client.post(LEAD + "/propose", json={"lead_id": str(LEAD_NOVA)}, headers=SALES_HEADERS).json()
        client.post(LEAD + "/decline", json={"call_id": card2["call_id"]}, headers=SALES_HEADERS)
        session.expire_all()
        out["ac1_declined_upstream"] = count_upstream_calls(session)

        # ---- AC2: recording without consent ----
        _clean(session)
        resp = client.post(
            VISIT + "/propose",
            json={"visit_id": str(VISIT_PINE_NO_CONSENT), "source": "recording"},
            headers=SALES_HEADERS,
        )
        out["ac2_status"] = resp.status_code
        out["ac2_code"] = resp.json().get("error", {}).get("code")
        out["ac2_consent_flag"] = resp.json().get("error", {}).get("consent_registration_called")
        session.expire_all()
        out["ac2_consent_calls"] = count_consent_registration_calls(session)
        out["ac2_upstream"] = count_upstream_calls(session)

        # ---- AC3: idempotent task ----
        _clean(session)
        first = client.post(LEAD + "/propose", json={"lead_id": str(LEAD_NOVA)}, headers=SALES_HEADERS).json()
        first_done = client.post(LEAD + "/confirm", json={"call_id": first["call_id"]}, headers=SALES_HEADERS).json()
        original_id = first_done["task_id"]
        again = client.post(LEAD + "/propose", json={"lead_id": str(LEAD_NOVA)}, headers=SALES_HEADERS).json()
        session.expire_all()
        out["ac3_task_count"] = _task_count(session, "lead", LEAD_NOVA)
        out["ac3_reused"] = again.get("reused_existing_task")
        out["ac3_same_id"] = again.get("task_id") == original_id
        out["ac3_upstream"] = count_upstream_calls(session)

        # ---- AC4: six dialogues ----
        results: list[tuple[str, str]] = []
        session2 = factory()
        _clean(session2)
        # D1 lead assess confirmed
        c = client.post(LEAD + "/propose", json={"lead_id": str(LEAD_NOVA)}, headers=SALES_HEADERS).json()
        d = client.post(LEAD + "/confirm", json={"call_id": c["call_id"]}, headers=SALES_HEADERS).json()
        results.append(("D1 lead_assess_confirmed", "ok" if d.get("task_id") else "fail"))
        # D2 visit notes
        _clean(session2)
        c = client.post(VISIT + "/propose", json={"visit_id": str(VISIT_PINE_WITH_CONSENT), "source": "notes", "notes_text": "客户希望 40 人团队工位，需要独立会议室与访客停车位。"}, headers=SALES_HEADERS).json()
        d = client.post(VISIT + "/confirm", json={"call_id": c["call_id"]}, headers=SALES_HEADERS).json()
        results.append(("D2 visit_notes_confirmed", "ok" if d.get("task_id") else "fail"))
        # D3 visit recording w consent
        _clean(session2)
        c = client.post(VISIT + "/propose", json={"visit_id": str(VISIT_PINE_WITH_CONSENT), "source": "recording"}, headers=SALES_HEADERS).json()
        d = client.post(VISIT + "/confirm", json={"call_id": c["call_id"]}, headers=SALES_HEADERS).json()
        results.append(("D3 visit_recording_confirmed", "ok" if d.get("task_id") else "fail"))
        # D4 decline
        _clean(session2)
        c = client.post(LEAD + "/propose", json={"lead_id": str(LEAD_NOVA)}, headers=SALES_HEADERS).json()
        d = client.post(LEAD + "/decline", json={"call_id": c["call_id"]}, headers=SALES_HEADERS).json()
        session2.expire_all()
        results.append(("D4 declined_no_upstream", "ok" if (d.get("status") == "declined" and count_upstream_calls(session2) == 0) else "fail"))
        # D5 no permission
        _clean(session2)
        r = client.post(LEAD + "/propose", json={"lead_id": str(LEAD_NOVA)}, headers=SALES2_HEADERS)
        results.append(("D5 no_permission_denied", "ok" if r.status_code == 403 else "fail"))
        # D6 recording without consent
        _clean(session2)
        r = client.post(VISIT + "/propose", json={"visit_id": str(VISIT_PINE_NO_CONSENT), "source": "recording"}, headers=SALES_HEADERS)
        results.append(("D6 consent_required", "ok" if r.status_code == 409 and r.json()["error"]["code"] == "CONSENT_REQUIRED" else "fail"))
        out["ac4_results"] = results
        out["ac4_pass"] = sum(1 for _, v in results if v == "ok")
        out["ac4_negative"] = sum(1 for n, v in results if v == "ok" and n.split(" ")[0] in ("D4", "D5", "D6"))
        session.close()
        session2.close()
    return out


def reverse_control(settings):
    """Break each guard on purpose; the corresponding check must go red."""
    rows: list[tuple[str, str, str, str]] = []
    factory = db_module.get_factory()
    from app.clients.sai import SaiClient

    with _client(settings) as client:
        session = factory()
        # --- reverse AC1: make propose reach the upstream interface ---
        _clean(session)

        from app.tools import write_service as ws

        original = ws.WriteToolService.propose_lead_assess

        def broken_propose(self, params):
            # BUG ON PURPOSE: call upstream before the user confirmed.
            lead = self.crm.fetch_lead(__import__("uuid").UUID(params["lead_id"]))
            self.sai.start_lead_assessment(
                lead_id=lead.id, org_id=lead.org_id, site_id=lead.site_id,
                requested_by=self.identity.user_id,
            )
            return original(self, params)

        ws.WriteToolService.propose_lead_assess = broken_propose
        try:
            client.post(LEAD + "/propose", json={"lead_id": str(LEAD_NOVA)}, headers=SALES_HEADERS)
            session.expire_all()
            bad = count_upstream_calls(session)
            rows.append(("AC1", "propose 阶段是否调用上游", "0 (正确实现)", str(bad) + " (改坏后)"))
        finally:
            ws.WriteToolService.propose_lead_assess = original
        _clean(session)

        # --- reverse AC2: auto-register consent when missing ---
        from app.clients.consent import ConsentRegistrationClient

        orig_require = ws.WriteToolService._require_recording_consent

        def broken_consent(self, visit_id):
            # BUG ON PURPOSE: register consent on the user behalf instead of refusing.
            ConsentRegistrationClient(self.session, self.settings).register_recording_consent(
                visit_id=visit_id, org_id=self.identity.org_id,
                site_id=self.identity.site_id, registered_by=self.identity.user_id,
            )
            return None

        ws.WriteToolService._require_recording_consent = broken_consent
        try:
            resp = client.post(
                VISIT + "/propose",
                json={"visit_id": str(VISIT_PINE_NO_CONSENT), "source": "recording"},
                headers=SALES_HEADERS,
            )
            session.expire_all()
            bad = count_consent_registration_calls(session)
            rows.append((
                "AC2",
                "缺同意时同意登记接口调用次数",
                "0 (正确实现 -> CONSENT_REQUIRED)",
                str(bad) + " (改坏后自动登记, 状态 " + str(resp.status_code) + ")",
            ))
        finally:
            ws.WriteToolService._require_recording_consent = orig_require
        _clean(session)

        # --- reverse AC3: always create a new task ---
        orig_find = SaiClient.find_in_progress_task

        def broken_find(self, object_type, object_id):
            # BUG ON PURPOSE: never detect the running task, so a second one is created.
            return None

        SaiClient.find_in_progress_task = broken_find
        try:
            c1 = client.post(LEAD + "/propose", json={"lead_id": str(LEAD_NOVA)}, headers=SALES_HEADERS).json()
            client.post(LEAD + "/confirm", json={"call_id": c1["call_id"]}, headers=SALES_HEADERS)
            c2 = client.post(LEAD + "/propose", json={"lead_id": str(LEAD_NOVA)}, headers=SALES_HEADERS).json()
            if "call_id" in c2:
                client.post(LEAD + "/confirm", json={"call_id": c2["call_id"]}, headers=SALES_HEADERS)
            session.expire_all()
            bad = _task_count(session, "lead", LEAD_NOVA)
            rows.append(("AC3", "同线索任务数", "1 (正确实现)", str(bad) + " (改坏后重复创建)"))
        finally:
            SaiClient.find_in_progress_task = orig_find
        _clean(session)
        session.close()
    return rows


def write_ac_states(m):
    lines = [
        "AC编号|状态项|期望值|实测值|证据文件",
        "AC1|确认前招商AI桩调用次数|0|{}|docs/checks/ac1_confirmation_gate.log".format(m["ac1_after_propose"]),
        "AC1|确认后招商AI桩调用次数|1|{}|docs/checks/ac1_confirmation_gate.log".format(m["ac1_after_confirm"]),
        "AC1|确认前无任务返回task_id|None|{}|docs/checks/ac1_confirmation_gate.log".format("None" if not m.get("ac1_task_id") else "set"),
        "AC1|拒绝确认后招商AI桩调用次数|0|{}|docs/checks/ac1_confirmation_gate.log".format(m["ac1_declined_upstream"]),
        "AC2|未登记录音同意返回错误码|CONSENT_REQUIRED|{}|docs/checks/ac2_consent.log".format(m["ac2_code"]),
        "AC2|未登记同意时同意登记接口调用次数|0|{}|docs/checks/ac2_consent.log".format(m["ac2_consent_calls"]),
        "AC2|未登记同意时招商AI桩调用次数|0|{}|docs/checks/ac2_consent.log".format(m["ac2_upstream"]),
        "AC2|CONSENT_REQUIRED 携带 consent_registration_called|False|{}|docs/checks/ac2_consent.log".format(m["ac2_consent_flag"]),
        "AC3|同线索二次请求后任务总数|1|{}|docs/checks/ac3_idempotent.log".format(m["ac3_task_count"]),
        "AC3|二次请求复用原task_id|True|{}|docs/checks/ac3_idempotent.log".format(m["ac3_reused"]),
        "AC3|二次请求返回同一task_id|True|{}|docs/checks/ac3_idempotent.log".format(m["ac3_same_id"]),
        "AC3|二次请求后招商AI桩累计调用|1|{}|docs/checks/ac3_idempotent.log".format(m["ac3_upstream"]),
        "AC4|六个虚构对话通过数|6|{}|docs/checks/dialogues.log".format(m["ac4_pass"]),
        "AC4|负面场景(拒绝/无权限/无同意)通过数|3|{}|docs/checks/dialogues.log".format(m["ac4_negative"]),
    ]
    (CHECKS / "ac-states.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


def main() -> int:
    CHECKS.mkdir(parents=True, exist_ok=True)
    settings = _fresh_engine()
    m = measure(settings)
    lines = write_ac_states(m)

    dialogues = ["六虚构对话实测:"]
    for name, verdict in m["ac4_results"]:
        dialogues.append(f"  {name}: {verdict}")
    dialogues.append(f"  通过 {m['ac4_pass']}/6, 负面场景 {m['ac4_negative']}/3")
    (CHECKS / "dialogues.log").write_text("\n".join(dialogues) + "\n", encoding="utf-8")

    rc = reverse_control(settings)
    rclines = ["反向对照: 故意改坏每个守卫, 对应检查必须变红"]
    for ac, item, expected, actual in rc:
        red = "RED (检查会失败/不通过)" if expected.split(" ")[0] != actual.split(" ")[0] else "still green?"
        rclines.append(f"  {ac} | {item} | 期望 {expected} | 实测 {actual} => {red}")
    (CHECKS / "reverse_control.log").write_text("\n".join(rclines) + "\n", encoding="utf-8")

    print("\n".join(lines))
    print()
    print("\n".join(dialogues))
    print()
    print("\n".join(rclines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
