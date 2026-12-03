"""Shared client plumbing for the upstream interface stubs."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from ..config import Settings
from ..errors import UpstreamUnavailable


@dataclass
class HttpCaller:
    """Thin wrapper so both clients share timeout and error mapping."""

    base_url: str
    settings: Settings

    def post(self, path: str, payload: dict, *, idempotency_key: str | None = None) -> dict:
        headers = {"Accept": "application/json", "User-Agent": "sai-write-tools/1.0"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        try:
            with httpx.Client(
                base_url=self.base_url.rstrip("/"),
                timeout=self.settings.outbound_timeout_seconds,
            ) as client:
                response = client.post(path, json=payload, headers=headers)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:  # network, timeout, non-2xx
            raise UpstreamUnavailable(
                "上游服务不可用：" + type(exc).__name__,
                details={"upstream": self.base_url, "retryable": True},
            ) from exc
