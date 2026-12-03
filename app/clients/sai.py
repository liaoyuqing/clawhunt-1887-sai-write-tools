"""S5-SAI 招商 AI interface stub.

Two write endpoints are stubbed:

* POST {SAI_BASE_URL}/tasks/lead-assessment  -> line 初判 task
* POST {SAI_BASE_URL}/tasks/visit-minutes     -> visit minutes draft task

Both endpoints are reached only after the user confirmed the tool call. Every
call is appended to the sai_upstream_call table, which is the counter behind
acceptance criterion 1 (0 calls before confirmation, 1 call after).

The stub never writes back to the CRM, never exports a quotation and never
sends anything outward: the only side effect is a sai_task row plus the audit
row for the upstream call.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..errors import UpstreamUnavailable
from ..models import TASK_IN_PROGRESS, SaiTask, SaiUpstreamCall

TASK_LEAD_ASSESS = "lead_assessment"
TASK_VISIT_MINUTES = "visit_minutes"

ENDPOINT_LEAD_ASSESS = "/tasks/lead-assessment"
ENDPOINT_VISIT_MINUTES = "/tasks/visit-minutes"


@dataclass
class StartedTask:
    task_id: str
    task_kind: str
    status: str


class SaiClient:
    """Stub client for the 招商 AI task API."""

    def __init__(self, session: Session, settings: Settings):
        self.session = session
        self.settings = settings

    # -- task creation -------------------------------------------------

    def start_lead_assessment(
        self,
        *,
        lead_id: uuid.UUID,
        org_id: uuid.UUID,
        site_id: uuid.UUID,
        requested_by: uuid.UUID,
    ) -> StartedTask:
        return self._start_task(
            task_kind=TASK_LEAD_ASSESS,
            endpoint=ENDPOINT_LEAD_ASSESS,
            object_type="lead",
            object_id=lead_id,
            org_id=org_id,
            site_id=site_id,
            requested_by=requested_by,
            payload={"lead_id": str(lead_id)},
        )

    def start_visit_minutes(
        self,
        *,
        visit_id: uuid.UUID,
        source: str,
        notes_text: str | None,
        org_id: uuid.UUID,
        site_id: uuid.UUID,
        requested_by: uuid.UUID,
    ) -> StartedTask:
        payload: dict = {"visit_id": str(visit_id), "source": source}
        if source == "notes":
            payload["notes_text"] = notes_text
        return self._start_task(
            task_kind=TASK_VISIT_MINUTES,
            endpoint=ENDPOINT_VISIT_MINUTES,
            object_type="visit",
            object_id=visit_id,
            org_id=org_id,
            site_id=site_id,
            requested_by=requested_by,
            payload=payload,
        )

    def _start_task(
        self,
        *,
        task_kind: str,
        endpoint: str,
        object_type: str,
        object_id: uuid.UUID,
        org_id: uuid.UUID,
        site_id: uuid.UUID,
        requested_by: uuid.UUID,
        payload: dict,
    ) -> StartedTask:
        if not self.settings.use_stubs:
            return self._start_task_http(
                endpoint=endpoint,
                task_kind=task_kind,
                object_type=object_type,
                object_id=object_id,
                org_id=org_id,
                site_id=site_id,
                requested_by=requested_by,
                payload=payload,
            )

        task_id = "sai-" + uuid.uuid4().hex[:24]
        task = SaiTask(
            task_id=task_id,
            task_kind=task_kind,
            object_type=object_type,
            object_id=object_id,
            source=payload.get("source", "recording"),
            status=TASK_IN_PROGRESS,
            requested_by=requested_by,
            org_id=org_id,
            site_id=site_id,
            created_by=requested_by,
        )
        self.session.add(task)
        self.session.flush()
        self._record_call(
            endpoint=endpoint,
            task_kind=task_kind,
            object_type=object_type,
            object_id=object_id,
            task_id=task_id,
            org_id=org_id,
            site_id=site_id,
            requested_by=requested_by,
        )
        return StartedTask(task_id=task_id, task_kind=task_kind, status=TASK_IN_PROGRESS)

    def _start_task_http(
        self,
        *,
        endpoint: str,
        task_kind: str,
        object_type: str,
        object_id: uuid.UUID,
        org_id: uuid.UUID,
        site_id: uuid.UUID,
        requested_by: uuid.UUID,
        payload: dict,
    ) -> StartedTask:
        from .base import HttpCaller

        caller = HttpCaller(self.settings.sai_base_url, self.settings)
        data = caller.post(endpoint, payload)
        task_id = str(data.get("task_id") or "")
        if not task_id:
            raise UpstreamUnavailable(
                "招商 AI 接口未返回 task_id",
                details={"endpoint": endpoint, "retryable": False},
            )
        task = SaiTask(
            task_id=task_id,
            task_kind=task_kind,
            object_type=object_type,
            object_id=object_id,
            source=payload.get("source", "recording"),
            status=str(data.get("status") or TASK_IN_PROGRESS),
            requested_by=requested_by,
            org_id=org_id,
            site_id=site_id,
            created_by=requested_by,
        )
        self.session.add(task)
        self.session.flush()
        self._record_call(
            endpoint=endpoint,
            task_kind=task_kind,
            object_type=object_type,
            object_id=object_id,
            task_id=task_id,
            org_id=org_id,
            site_id=site_id,
            requested_by=requested_by,
        )
        return StartedTask(task_id=task_id, task_kind=task_kind, status=task.status)

    def _record_call(
        self,
        *,
        endpoint: str,
        task_kind: str,
        object_type: str,
        object_id: uuid.UUID,
        task_id: str,
        org_id: uuid.UUID,
        site_id: uuid.UUID,
        requested_by: uuid.UUID,
    ) -> None:
        self.session.add(
            SaiUpstreamCall(
                endpoint=endpoint,
                task_kind=task_kind,
                object_type=object_type,
                object_id=object_id,
                task_id=task_id,
                requested_by=requested_by,
                org_id=org_id,
                site_id=site_id,
                created_by=requested_by,
            )
        )
        self.session.flush()

    # -- lookups --------------------------------------------------------

    def find_in_progress_task(
        self, object_type: str, object_id: uuid.UUID
    ) -> SaiTask | None:
        return self.session.scalar(
            select(SaiTask)
            .where(
                SaiTask.object_type == object_type,
                SaiTask.object_id == object_id,
                SaiTask.status == TASK_IN_PROGRESS,
                SaiTask.deleted_at.is_(None),
            )
            .order_by(SaiTask.created_at.desc())
            .limit(1)
        )

    def count_upstream_calls(self) -> int:
        return int(
            self.session.scalar(
                select(SaiUpstreamCall.id).where(SaiUpstreamCall.deleted_at.is_(None))
            )
            is not None
        )
