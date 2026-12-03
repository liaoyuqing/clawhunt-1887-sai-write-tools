"""Registration of the two internal_write tools.

sai_start_lead_assess(lead_id)
    Start a 招商 AI lead assessment (线索初判).

sai_start_visit_minutes(visit_id, source, notes_text?)
    Start a 招商 AI visit minutes draft (纪要起草). source is recording or
    notes; notes_text (20-5000 characters) is required when source is notes.

Both tools are internal_write and needs_confirmation=True: the model may
only PROPOSE the call; the 招商 AI interface is reached after the user
confirmed the card. Neither tool writes back to the CRM, exports a quotation
or sends anything outward.
"""

from __future__ import annotations

from ..clients.crm import CrmClient
from ..clients.sai import SaiClient
from ..config import Settings
from ..iam import Identity
from .registry import KIND_INTERNAL_WRITE, ToolSpec, is_registered, register
from .schema import LeadAssessParams, VisitMinutesParams
from .write_service import TOOL_LEAD_ASSESS, TOOL_VISIT_MINUTES, WriteToolService

LEAD_ASSESS_DESCRIPTION = (
    "发起招商 AI 对某条线索的初判任务。参数 lead_id 为线索 ID。"
    "这是写入类工具：模型只能提出调用，必须先出确认卡，用户确认后才真正调用招商 AI 接口。"
    "调用前会检查当前用户对该线索的编辑权限；已有进行中的任务时直接返回原 task_id，不重复创建。"
    "工具不会写回 CRM、不会导出报价、不会对外发送。"
)

VISIT_MINUTES_DESCRIPTION = (
    "发起招商 AI 对某次拜访的纪要草稿起草任务。参数 visit_id 为拜访 ID，source 取 recording 或 notes；"
    "source=notes 时必须附 notes_text 手写要点（20–5000 字）。"
    "这是写入类工具：模型只能提出调用，必须先出确认卡，用户确认后才真正调用招商 AI 接口。"
    "source=recording 但未登记录音同意时返回 CONSENT_REQUIRED，助手提示先登记，不会替用户勾选同意。"
    "调用前会检查当前用户对该拜访的编辑权限；已有进行中的任务时直接返回原 task_id，不重复创建。"
    "工具不会写回 CRM、不会导出报价、不会对外发送。"
)


def build_service(
    session,
    settings: Settings,
    identity: Identity,
) -> WriteToolService:
    return WriteToolService(
        session,
        settings,
        identity,
        crm=CrmClient(session, settings),
        sai=SaiClient(session, settings),
    )


def register_sai_write_tools(char_budget: int = 3000) -> None:
    """Register both tools. Idempotent: re-registering is a no-op."""
    if is_registered(TOOL_LEAD_ASSESS) and is_registered(TOOL_VISIT_MINUTES):
        return
    register(
        ToolSpec(
            name=TOOL_LEAD_ASSESS,
            description=LEAD_ASSESS_DESCRIPTION,
            parameters=LeadAssessParams.parameter_schema(),
            handler=_lead_assess_handler,
            kind=KIND_INTERNAL_WRITE,
            needs_confirmation=True,
            char_budget=char_budget,
            tags=("招商AI", "线索", "写入"),
        )
    )
    register(
        ToolSpec(
            name=TOOL_VISIT_MINUTES,
            description=VISIT_MINUTES_DESCRIPTION,
            parameters=VisitMinutesParams.parameter_schema(),
            handler=_visit_minutes_handler,
            kind=KIND_INTERNAL_WRITE,
            needs_confirmation=True,
            char_budget=char_budget,
            tags=("招商AI", "拜访", "纪要", "写入"),
        )
    )


def _lead_assess_handler(session, settings, identity, params: dict) -> dict:
    """Propose phase: the model asks, the user has not confirmed yet."""
    service = build_service(session, settings, identity)
    outcome = service.propose_lead_assess(params)
    return outcome.payload


def _visit_minutes_handler(session, settings, identity, params: dict) -> dict:
    """Propose phase: the model asks, the user has not confirmed yet."""
    service = build_service(session, settings, identity)
    outcome = service.propose_visit_minutes(params)
    return outcome.payload
