"""Typed application errors mapped onto HTTP responses.

Tool-level refusals (permission, argument, missing consent) are first-class
error codes so the assistant runtime can tell the model what to do next
instead of showing a generic 500.
"""

from __future__ import annotations


class AppError(Exception):
    code = "error"
    http_status = 400

    def __init__(self, message: str, *, field: str | None = None, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.field = field
        self.details = details or {}

    def to_payload(self) -> dict:
        error: dict = {"code": self.code, "message": self.message}
        if self.field:
            error["field"] = self.field
        for key, value in self.details.items():
            error.setdefault(key, value)
        return {"error": error}


class Unauthenticated(AppError):
    code = "unauthenticated"
    http_status = 401


class PermissionDenied(AppError):
    code = "permission_denied"
    http_status = 403


class InvalidArgument(AppError):
    code = "invalid_argument"
    http_status = 422


class NotFound(AppError):
    code = "not_found"
    http_status = 404


class ConsentRequired(AppError):
    """Recording consent is not registered for the visit.

    The tool only reports the missing consent. It never registers consent on
    the user behalf, so the consent-registration call count stays at zero.
    """

    code = "CONSENT_REQUIRED"
    http_status = 409


class ConfirmationConflict(AppError):
    """The pending confirmation cannot be executed as asked."""

    code = "confirmation_conflict"
    http_status = 409


class UpstreamUnavailable(AppError):
    code = "upstream_unavailable"
    http_status = 502
