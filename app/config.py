"""Runtime configuration.

Every value is read from the process environment; nothing is committed to the
repository. Missing optional values fall back to safe local-development
defaults, and the upstream clients refuse to run in non-stub mode when a
required variable is missing.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_BUDGET = 3000
DEFAULT_CONFIRMATION_TTL = 900
CRM_KEY_ENV = "CRM_API_KEY"
SAI_KEY_ENV = "SAI_API_KEY"

_TRUE = {"1", "true", "yes", "on"}


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///./dev.db"
    database_schema: str = ""
    crm_base_url: str = ""
    sai_base_url: str = ""
    use_stubs: bool = True
    result_char_budget: int = DEFAULT_BUDGET
    outbound_timeout_seconds: float = 5.0
    app_env: str = "dev"
    confirmation_ttl_seconds: int = DEFAULT_CONFIRMATION_TTL

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            database_url=_env("DATABASE_URL", "sqlite:///./dev.db"),
            database_schema=_env("DATABASE_SCHEMA", ""),
            crm_base_url=_env("CRM_BASE_URL", ""),
            sai_base_url=_env("SAI_BASE_URL", ""),
            use_stubs=_env("SAI_WRITE_USE_STUBS", "true").strip().lower() in _TRUE,
            result_char_budget=int(_env("SAI_WRITE_CHAR_BUDGET", str(DEFAULT_BUDGET))),
            outbound_timeout_seconds=float(_env("OUTBOUND_TIMEOUT_SECONDS", "5")),
            app_env=_env("APP_ENV", "dev"),
            confirmation_ttl_seconds=int(
                _env("SAI_WRITE_CONFIRMATION_TTL_SECONDS", str(DEFAULT_CONFIRMATION_TTL))
            ),
        )

    def missing_upstream_settings(self) -> list[str]:
        """Names of settings that must be supplied before the real clients can run."""
        missing: list[str] = []
        if not self.use_stubs:
            if not self.crm_base_url:
                missing.append("CRM_BASE_URL")
            if not self.sai_base_url:
                missing.append("SAI_BASE_URL")
            for name in (CRM_KEY_ENV, SAI_KEY_ENV):
                if not os.environ.get(name):
                    missing.append(name)
        return missing
