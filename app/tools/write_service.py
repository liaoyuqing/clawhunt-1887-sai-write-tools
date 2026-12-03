"""Shared service for the two internal_write tools.

Flow of one tool call (same for both tools):

1. The model proposes the call (POST .../propose). The service validates the
   arguments, checks the edit permission on the target object, checks the
   recording consent when source=recording, and looks for an in-progress task
   for the same object. NO call to the 招商 AI interface happens here.
2. The service returns a confirmation card carrying a call_id. The runtime
   shows the card to the user.
3. The user confirms (POST .../confirm with that call_id). The service re-runs
   every check, and only now calls the 招商 AI interface and gets a task_id.
4. The service returns a review-progress card: the draft goes into the user
   review queue and is written to the CRM only after the user confirms there.

The user may also decline (POST .../decline). A declined call never reaches
the 招商 AI interface.

Guard rails implemented here:

* the 招商 AI interface is only reachable from the confirmed branch, and only
  for a call_id that this service itself issued to the same user;
* consent is never registered on the user behalf (this module contains no
  consent-registration call at all);
* an in-progress task for the same object short-circuits: the original
  task_id is returned and no second task is created;
* nothing here writes back to the CRM, exports a quotation or sends anything
  outward.
"""

from __future__ import annotations

import datetime as dt
import json
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clients.crm import CrmClient
from ..clients.sai import SaiClient
from ..config import Settings
from ..errors import (
    ConfirmationConflict,
    ConsentRequired,
    InvalidArgument,
    PermissionDenied,
)
from ..iam import Identity
from ..models import OBJECT_LEAD, OBJECT_VISIT, SaiTask, SaiToolCall
from ..permissions import has_edit_permission

STATE_AWAITING_CONFIRMATION = "awaiting_confirmation"
STATE_CONFIRMED = "confirmed"
STATE_DECLINED = "declined"

OUTCOME_CONFIRMATION_REQUIRED = "confirmation_required"
OUTCOME_TASK_STARTED = "task_started"
OUTCOME_EXISTING_TASK = "existing_task_returned"
OUTCOME_DECLINED = "declined_by_user"

REVIEW_QUEUE_TEXT = "草稿生成后进入你的复核队列，确认后才会写入 CRM"

TOOL_LEAD_ASSESS = "sai_start_lead_assess"
TOOL_VISIT_MINUTES = "sai_start_visit_minutes"


@dataclass
class ToolCallOutcome:
    """What a tool call returns to the assistant runtime."""

    payload: dict
    http_status: int = 200


class WriteToolService:
    def __init__(
        self,
        session: Session,
        settings: Settings,
        identity: Identity,
        *,
        crm: CrmClient | None = None,
        sai: SaiClient | None = None,
    ):
        self.session = session
        self.settings = settings
        self.identity = identity
        self.crm = crm or CrmClient(session, settings)
        self.sai = sai or SaiClient(session, settings)

    # -- propose (no upstream call) -------------------------------------

    def propose_lead_assess(self, params: dict) -> ToolCallOutcome:
        lead_id = _parse_uuid(params.get("lead_id"), "lead_id")
        lead = self.crm.fetch_lead(lead_id)
        self._require_edit_permission(OBJECT_LEAD, lead.id, lead.org_id, lead.site_id)
        existing = self.sai.find_in_progress_task(OBJECT_LEAD, lead.id)
        if existing is not None:
            return self._existing_task_outcome(
                TOOL_LEAD_ASSESS, existing, OBJECT_LEAD, lead.id, lead.company_name
            )
        return self._propose(
            tool_name=TOOL_LEAD_ASSESS,
            object_type=OBJECT_LEAD,
            object_id=lead.id,
            arguments={"lead_id": str(lead.id)},
            summary="为线索「" + lead.company_name + "」发起招商 AI 线索初判",
        )

    def propose_visit_minutes(self, params: dict) -> ToolCallOutcome:
        visit_id = _parse_uuid(params.get("visit_id"), "visit_id")
        source = _parse_source(params.get("source"))
        notes_text = params.get("notes_text")
        notes_text = _validate_notes_text(source, notes_text)
        visit = self.crm.fetch_visit(visit_id)
        self._require_edit_permission(OBJECT_VISIT, visit.visit_id, visit.org_id, visit.site_id)
        if source == "recording":
            self._require_recording_consent(visit.visit_id)
        existing = self.sai.find_in_progress_task(OBJECT_VISIT, visit.visit_id)
        if existing is not None:
            return self._existing_task_outcome(
                TOOL_VISIT_MINUTES, existing, OBJECT_VISIT, visit.visit_id, visit.title,
            )
        arguments: dict = {"visit_id": str(visit.visit_id), "source": source}
        if source == "notes":
            arguments["notes_text"] = notes_text
        return self._propose(
            tool_name=TOOL_VISIT_MINUTES,
            object_type=OBJECT_VISIT,
            object_id=visit.visit_id,
            arguments=arguments,
            summary="为拜访「" + (visit.title or str(visit.visit_id)) + "」起草招商 AI 纪要草稿",
        )

    # -- confirm (the only branch that reaches the 招商 AI interface) ----

    def confirm(self, tool_name: str, call_id: str | None) -> ToolCallOutcome:
        call = self._load_pending_call(tool_name, call_id)
        arguments = json.loads(call.arguments_json or "{}")
        if tool_name == TOOL_LEAD_ASSESS:
            return self._confirm_lead_assess(call, arguments)
        return self._confirm_visit_minutes(call, arguments)


    def decline(self, tool_name: str, call_id: str | None) -> ToolCallOutcome:
        """The user refused the confirmation: no upstream call, task created."""
        call = self._load_pending_call(tool_name, call_id)
        call.state = STATE_DECLINED
        call.outcome = OUTCOME_DECLINED
        self.session.flush()
        return ToolCallOutcome(
            payload={
                "tool": tool_name,
                "status": "declined",
                "call_id": call.call_id,
                "upstream_called": False,
                "task_id": None,
                "message": "已取消本次招商 AI 任务发起，招商 AI 接口未被调用。",
            }
        )

    # -- confirm internals ----------------------------------------------

    def _confirm_lead_assess(self, call: SaiToolCall, arguments: dict) -> ToolCallOutcome:
        lead_id = _parse_uuid(arguments.get("lead_id"), "lead_id")
        lead = self.crm.fetch_lead(lead_id)
        self._require_edit_permission(OBJECT_LEAD, lead.id, lead.org_id, lead.site_id)
        existing = self.sai.find_in_progress_task(OBJECT_LEAD, lead.id)
        if existing is not None:
            return self._existing_task_outcome(
                TOOL_LEAD_ASSESS, existing, OBJECT_LEAD, lead.id, lead.company_name
            )
        started = self.sai.start_lead_assessment(
            lead_id=lead.id,
            org_id=lead.org_id,
            site_id=lead.site_id,
            requested_by=self.identity.user_id,
        )
        return self._confirmed(
            call, TOOL_LEAD_ASSESS, OBJECT_LEAD, lead.id, lead.company_name, started
        )

    def _confirm_visit_minutes(self, call: SaiToolCall, arguments: dict) -> ToolCallOutcome:
        visit_id = _parse_uuid(arguments.get("visit_id"), "visit_id")
        source = _parse_source(arguments.get("source"))
        notes_text = arguments.get("notes_text")
        visit = self.crm.fetch_visit(visit_id)
        self._require_edit_permission(OBJECT_VISIT, visit.visit_id, visit.org_id, visit.site_id)
        if source == "recording":
            self._require_recording_consent(visit.visit_id)
        existing = self.sai.find_in_progress_task(OBJECT_VISIT, visit.visit_id)
        if existing is not None:
            return self._existing_task_outcome(
                TOOL_VISIT_MINUTES, existing, OBJECT_VISIT, visit.visit_id, visit.title,
            )
        started = self.sai.start_visit_minutes(
            visit_id=visit.visit_id,
            source=source,
            notes_text=notes_text,
            org_id=visit.org_id,
            site_id=visit.site_id,
            requested_by=self.identity.user_id,
        )
        return self._confirmed(
            call, TOOL_VISIT_MINUTES, OBJECT_VISIT, visit.visit_id, visit.title, started
        )

    # -- shared internals ------------------------------------------------

    def _load_pending_call(self, tool_name: str, call_id: str | None) -> SaiToolCall:
        if not isinstance(call_id, str) or not call_id.strip():
            raise InvalidArgument("缺少 call_id，无法确认本次工具调用", field="call_id")
        call = self.session.scalar(
            select(SaiToolCall).where(SaiToolCall.call_id == call_id.strip())
        )
        if call is None:
            raise InvalidArgument("call_id 不存在", field="call_id")
        if call.tool_name != tool_name:
            raise InvalidArgument(
                "call_id 与工具不匹配", field="call_id", details={"tool": tool_name}
            )
        if call.user_id != self.identity.user_id:
            raise PermissionDenied("该工具调用不属于当前用户", field="call_id")
        if call.state != STATE_AWAITING_CONFIRMATION:
            raise ConfirmationConflict(
                "该工具调用已处理过，不能重复确认",
                field="call_id",
                details={"state": call.state},
            )
        age = (dt.datetime.now(tz=dt.UTC) - _as_utc(call.created_at)).total_seconds()
        if age > self.settings.confirmation_ttl_seconds:
            call.state = STATE_DECLINED
            call.outcome = "confirmation_expired"
            self.session.flush()
            raise ConfirmationConflict(
                "确认卡片已过期，请重新发起",
                field="call_id",
                details={"max_age_seconds": self.settings.confirmation_ttl_seconds},
            )
        return call

    def _require_edit_permission(
        self, object_type: str, object_id: uuid.UUID, org_id: uuid.UUID, site_id: uuid.UUID
    ) -> None:
        allowed = has_edit_permission(
            self.session,
            self.identity,
            object_type=object_type,
            object_id=object_id,
            org_id=org_id,
            site_id=site_id,
        )
        if not allowed:
            label = "线索" if object_type == OBJECT_LEAD else "拜访"
            raise PermissionDenied(
                "当前用户对该" + label + "没有编辑权限，无法发起该任务",
                field=object_type + "_id",
                details={
                    "object_type": object_type,
                    "object_id": str(object_id),
                    "required_permission": "edit",
                },
            )

    def _require_recording_consent(self, visit_id: uuid.UUID) -> None:
        """Consent is only READ here. The tool never registers it."""
        consent = self.crm.fetch_recording_consent(visit_id)
        if consent is not None:
            return
        raise ConsentRequired(
            "该拜访尚未登记录音同意，请先登记录音同意后再发起纪要起草",
            field="source",
            details={
                "visit_id": str(visit_id),
                "consent_type": "recording",
                "consent_registration_called": False,
                "next_step": "请先在拜访记录中登记录音同意，登记完成后再发起纪要起草",
            },
        )

    def _propose(
        self,
        *,
        tool_name: str,
        object_type: str,
        object_id: uuid.UUID,
        arguments: dict,
        summary: str,
    ) -> ToolCallOutcome:
        """Build the confirmation card. No upstream call happens in this branch."""
        call = SaiToolCall(
            call_id="call-" + uuid.uuid4().hex[:24],
            tool_name=tool_name,
            state=STATE_AWAITING_CONFIRMATION,
            outcome=OUTCOME_CONFIRMATION_REQUIRED,
            user_id=self.identity.user_id,
            object_type=object_type,
            object_id=object_id,
            arguments_json=json.dumps(arguments, ensure_ascii=False),
            org_id=self.identity.org_id,
            site_id=self.identity.site_id,
            created_by=self.identity.user_id,
        )
        self.session.add(call)
        self.session.flush()
        return ToolCallOutcome(
            payload={
                "tool": tool_name,
                "status": OUTCOME_CONFIRMATION_REQUIRED,
                "needs_confirmation": True,
                "call_id": call.call_id,
                "upstream_called": False,
                "confirmation_card": {
                    "title": "确认后调用招商 AI",
                    "summary": summary,
                    "detail": REVIEW_QUEUE_TEXT,
                    "arguments": arguments,
                    "object_type": object_type,
                    "object_id": str(object_id),
                    "upstream_called": False,
                },
            }
        )

    def _confirmed(
        self,
        call: SaiToolCall,
        tool_name: str,
        object_type: str,
        object_id: uuid.UUID,
        object_label: str,
        started,
    ) -> ToolCallOutcome:
        call.state = STATE_CONFIRMED
        call.outcome = OUTCOME_TASK_STARTED
        call.task_id = started.task_id
        self.session.flush()
        return ToolCallOutcome(
            payload={
                "tool": tool_name,
                "status": "ok",
                "call_id": call.call_id,
                "task_id": started.task_id,
                "task_status": started.status,
                "upstream_called": True,
                "review_progress_card": {
                    "title": "复核进度",
                    "object_label": object_label,
                    "task_id": started.task_id,
                    "task_status": started.status,
                    "message": REVIEW_QUEUE_TEXT,
                    "crm_written": False,
                    "quotation_exported": False,
                    "outbound_message_sent": False,
                },
            }
        )

    def _existing_task_outcome(
        self,
        tool_name: str,
        task: SaiTask,
        object_type: str,
        object_id: uuid.UUID,
        object_label: str,
    ) -> ToolCallOutcome:
        """An in-progress task already exists: return its task_id, create nothing."""
        return ToolCallOutcome(
            payload={
                "tool": tool_name,
                "status": "ok",
                "task_id": task.task_id,
                "task_status": task.status,
                "reused_existing_task": True,
                "task_created": False,
                "upstream_called": False,
                "review_progress_card": {
                    "title": "复核进度",
                    "object_label": object_label,
                    "task_id": task.task_id,
                    "task_status": task.status,
                    "message": REVIEW_QUEUE_TEXT,
                    "note": "该对象已有进行中的招商 AI 任务，已返回原任务，未重复创建",
                    "crm_written": False,
                    "quotation_exported": False,
                    "outbound_message_sent": False,
                },
            }
        )


def _as_utc(value: dt.datetime) -> dt.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.UTC)
    return value.astimezone(dt.UTC)


def _parse_uuid(raw, field: str) -> uuid.UUID:
    if not isinstance(raw, str) or not raw.strip():
        raise InvalidArgument(field + " 必须是 UUID 字符串", field=field)
    try:
        return uuid.UUID(raw.strip())
    except ValueError as exc:
        raise InvalidArgument(field + " 不是合法 UUID", field=field) from exc


def _parse_source(raw) -> str:
    if raw not in ("recording", "notes"):
        raise InvalidArgument(
            "source 只能是 recording 或 notes", field="source", details={"allowed": ["recording", "notes"]}
        )
    return raw


def _validate_notes_text(source: str, notes_text) -> str | None:
    if source != "notes":
        # source=recording uses the recording as the material.
        return None
    if not isinstance(notes_text, str) or not notes_text.strip():
        raise InvalidArgument(
            "source=notes 时必须提供 notes_text 手写要点", field="notes_text"
        )
    length = len(notes_text.strip())
    if length < 20 or length > 5000:
        raise InvalidArgument(
            "notes_text 长度必须在 20–5000 字之间",
            field="notes_text",
            details={"min_length": 20, "max_length": 5000, "actual_length": length},
        )
    return notes_text.strip()
