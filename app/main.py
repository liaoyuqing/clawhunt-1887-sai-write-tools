"""FastAPI application exposing the two internal_write tools.

Surfaces:

* GET  /api/v1/tools                      - registered tool descriptors
* POST /api/v1/tools/sai_start_lead_assess/propose
* POST /api/v1/tools/sai_start_lead_assess/confirm
* POST /api/v1/tools/sai_start_lead_assess/decline
* POST /api/v1/tools/sai_start_visit_minutes/propose
* POST /api/v1/tools/sai_start_visit_minutes/confirm
* POST /api/v1/tools/sai_start_visit_minutes/decline

The propose endpoints are what the model calls; they never reach the 招商 AI
interface. Only the confirm endpoints do, and only for a call_id that was
issued to the same user.

Errors leave as a stable JSON envelope so the runtime can react to
permission_denied / CONSENT_REQUIRED / invalid_argument without parsing
prose.
"""

from __future__ import annotations

import datetime as dt

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from . import __version__
from .audit import count_consent_registration_calls, count_upstream_calls
from .config import Settings
from .db import create_all, get_session
from .errors import AppError, InvalidArgument
from .iam import identity_from_headers
from .tools.registry import tool_descriptors
from .tools.sai_write_tools import build_service, register_sai_write_tools
from .tools.schema import LeadAssessParams, VisitMinutesParams
from .tools.write_service import TOOL_LEAD_ASSESS, TOOL_VISIT_MINUTES

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(
        title="Membership-space 招商 AI write tools",
        version=__version__,
        description=(
            "internal_write tools sai_start_lead_assess and sai_start_visit_minutes: "
            "the assistant proposes, the user confirms, then the 招商 AI interface is called."
        ),
    )
    app.state.settings = settings

    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        return JSONResponse(status_code=exc.http_status, content=exc.to_payload())

    @app.exception_handler(ValidationError)
    async def _validation_error(request: Request, exc: ValidationError):
        errors = [
            {
                "field": ".".join(str(part) for part in item.get("loc", ())),
                "message": item.get("msg", ""),
                "type": item.get("type", ""),
            }
            for item in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "invalid_argument",
                    "message": "参数校验失败：" + "; ".join(
                        (e["field"] or "参数") + " " + e["message"] for e in errors
                    ),
                    "details": errors,
                }
            },
        )

    @app.get("/healthz")
    def healthz():
        return {
            "status": "ok",
            "version": __version__,
            "env": settings.app_env,
            "stubs": settings.use_stubs,
            "missing_upstream_settings": settings.missing_upstream_settings(),
        }

    @app.get(API_PREFIX + "/tools")
    def list_tools():
        register_sai_write_tools(settings.result_char_budget)
        return {"tools": tool_descriptors(), "count": len(tool_descriptors())}

    @app.post(API_PREFIX + "/tools/sai_start_lead_assess/propose")
    def propose_lead_assess(request: Request, body: dict, session: Session = Depends(get_session)):
        identity = identity_from_headers(dict(request.headers))
        params = _validate_lead_assess(body)
        service = build_service(session, settings, identity)
        outcome = service.propose_lead_assess(params)
        return _envelope(outcome.payload, session)

    @app.post(API_PREFIX + "/tools/sai_start_lead_assess/confirm")
    def confirm_lead_assess(request: Request, body: dict, session: Session = Depends(get_session)):
        identity = identity_from_headers(dict(request.headers))
        service = build_service(session, settings, identity)
        outcome = service.confirm(TOOL_LEAD_ASSESS, body.get("call_id"))
        return _envelope(outcome.payload, session)

    @app.post(API_PREFIX + "/tools/sai_start_lead_assess/decline")
    def decline_lead_assess(request: Request, body: dict, session: Session = Depends(get_session)):
        identity = identity_from_headers(dict(request.headers))
        service = build_service(session, settings, identity)
        outcome = service.decline(TOOL_LEAD_ASSESS, body.get("call_id"))
        return _envelope(outcome.payload, session)

    @app.post(API_PREFIX + "/tools/sai_start_visit_minutes/propose")
    def propose_visit_minutes(request: Request, body: dict, session: Session = Depends(get_session)):
        identity = identity_from_headers(dict(request.headers))
        params = _validate_visit_minutes(body)
        service = build_service(session, settings, identity)
        outcome = service.propose_visit_minutes(params)
        return _envelope(outcome.payload, session)

    @app.post(API_PREFIX + "/tools/sai_start_visit_minutes/confirm")
    def confirm_visit_minutes(request: Request, body: dict, session: Session = Depends(get_session)):
        identity = identity_from_headers(dict(request.headers))
        service = build_service(session, settings, identity)
        outcome = service.confirm(TOOL_VISIT_MINUTES, body.get("call_id"))
        return _envelope(outcome.payload, session)

    @app.post(API_PREFIX + "/tools/sai_start_visit_minutes/decline")
    def decline_visit_minutes(request: Request, body: dict, session: Session = Depends(get_session)):
        identity = identity_from_headers(dict(request.headers))
        service = build_service(session, settings, identity)
        outcome = service.decline(TOOL_VISIT_MINUTES, body.get("call_id"))
        return _envelope(outcome.payload, session)

    @app.get(API_PREFIX + "/audit/counters")
    def audit_counters(session: Session = Depends(get_session)):
        """Machine-readable counters used by the acceptance tests."""
        return {
            "sai_upstream_calls": count_upstream_calls(session),
            "consent_registration_calls": count_consent_registration_calls(session),
        }

    @app.on_event("startup")
    def _startup() -> None:
        create_all()

    return app


def _envelope(payload: dict, session: Session) -> dict:
    body = dict(payload)
    body.setdefault("generated_at", dt.datetime.now(tz=dt.UTC).replace(microsecond=0).isoformat())
    body["counters"] = {
        "sai_upstream_calls": count_upstream_calls(session),
        "consent_registration_calls": count_consent_registration_calls(session),
    }
    return body


def _validate_lead_assess(body: dict) -> dict:
    try:
        params = LeadAssessParams.model_validate(body)
    except ValidationError as exc:
        raise InvalidArgument(
            "参数校验失败：" + _first_error(exc),
            details={"errors": _error_items(exc)},
        ) from exc
    return params.model_dump()


def _validate_visit_minutes(body: dict) -> dict:
    try:
        params = VisitMinutesParams.model_validate(body)
    except ValidationError as exc:
        raise InvalidArgument(
            "参数校验失败：" + _first_error(exc),
            details={"errors": _error_items(exc)},
        ) from exc
    return params.model_dump()


def _error_items(exc: ValidationError) -> list[dict]:
    items: list[dict] = []
    for item in exc.errors():
        loc = item.get("loc") or ()
        items.append(
            {
                "field": ".".join(str(part) for part in loc),
                "message": str(item.get("msg", "")),
                "type": str(item.get("type", "")),
            }
        )
    return items


def _first_error(exc: ValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "参数校验失败"
    first = errors[0]
    loc = ".".join(str(part) for part in (first.get("loc") or ()))
    return (loc or "参数") + " " + str(first.get("msg", ""))


app = create_app()


def serve() -> None:  # pragma: no cover - entry point
    import os

    import uvicorn

    options: dict = {"port": int(os.environ.get("PORT", "8000")), "reload": False}
    bind_host = os.environ.get("HOST")
    if bind_host:
        options["host"] = bind_host
    uvicorn.run("app.main:app", **options)
