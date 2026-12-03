"""S2-IAM stub: identity, role, data scope and object edit permission.

Two modes, chosen by IAM_MODE:

* signed (default): every request must also carry x-iam-timestamp and
  x-iam-signature, an HMAC-SHA256 over the canonical identity string keyed
  with IAM_SHARED_SECRET. A forged or replayed header set is refused with 401
  before any data is read. This is the only mode that is reachable without
  configuration, so a deployment that forgets to configure identity fails
  closed instead of trusting whatever headers arrive.
* trusted_gateway (opt-in, local development only): the gateway strips inbound
  x-iam-* headers and injects its own. It is never a default: the process must
  set IAM_MODE=trusted_gateway explicitly *and* run with a development
  APP_ENV (dev / development / test / local). Any other combination is
  refused with 401 before a request touches business data.

The S2-IAM ticket replaces both with a verified JWT; Identity and the scope
helpers stay unchanged, so only identity_from_headers is rewritten.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass

from .errors import Unauthenticated

ROLE_SALES = "sales"
ROLE_MANAGER = "manager"
ROLE_ORG_ADMIN = "org_admin"
MANAGER_ROLES = frozenset({ROLE_MANAGER, ROLE_ORG_ADMIN})
VALID_ROLES = frozenset({ROLE_SALES, ROLE_MANAGER, ROLE_ORG_ADMIN})

MODE_TRUSTED = "trusted_gateway"
MODE_SIGNED = "signed"

H_USER = "x-iam-user-id"
H_ROLE = "x-iam-role"
H_ORG = "x-iam-org-id"
H_SITE = "x-iam-site-id"
H_SITES = "x-iam-managed-sites"
H_NAME = "x-iam-display-name"
H_TS = "x-iam-timestamp"
H_SIG = "x-iam-signature"

SIGNATURE_TOLERANCE_SECONDS = 300


@dataclass(frozen=True)
class Identity:
    user_id: uuid.UUID
    role: str
    org_id: uuid.UUID
    site_id: uuid.UUID
    managed_site_ids: tuple[uuid.UUID, ...]
    display_name: str = ""

    @property
    def is_manager(self) -> bool:
        return self.role in MANAGER_ROLES

    def can_see_site(self, site_id: uuid.UUID) -> bool:
        if site_id == self.site_id:
            return True
        return self.is_manager and site_id in self.managed_site_ids


def _uuid_header(headers: Mapping[str, str], key: str, required: bool = True) -> uuid.UUID | None:
    raw = (headers.get(key) or "").strip()
    if not raw:
        if required:
            raise Unauthenticated(f"缺少身份头 {key}，无法确认调用者身份")
        return None
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise Unauthenticated(f"身份头 {key} 不是合法 UUID") from exc


def canonical_string(headers: Mapping[str, str], timestamp: str) -> str:
    """The exact byte string a caller must sign to prove who they are."""
    parts = [
        (headers.get(H_USER) or "").strip(),
        (headers.get(H_ROLE) or "").strip().lower(),
        (headers.get(H_ORG) or "").strip(),
        (headers.get(H_SITE) or "").strip(),
        (headers.get(H_SITES) or "").strip(),
        (headers.get(H_NAME) or "").strip(),
        timestamp,
    ]
    return "|".join(parts)


def sign(headers: Mapping[str, str], timestamp: str, secret: str) -> str:
    payload = canonical_string(headers, timestamp).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_signature(headers: Mapping[str, str], secret: str) -> None:
    timestamp = (headers.get(H_TS) or "").strip()
    signature = (headers.get(H_SIG) or "").strip().lower()
    if not timestamp or not signature:
        raise Unauthenticated("签名模式下缺少 x-iam-timestamp 或 x-iam-signature")
    try:
        issued = int(timestamp)
    except ValueError as exc:
        raise Unauthenticated("x-iam-timestamp 不是 Unix 秒") from exc
    if abs(time.time() - issued) > SIGNATURE_TOLERANCE_SECONDS:
        raise Unauthenticated("身份签名已过期，请重新签发", details={"max_skew_seconds": SIGNATURE_TOLERANCE_SECONDS})
    expected = sign(headers, timestamp, secret)
    if not hmac.compare_digest(expected, signature):
        raise Unauthenticated("身份签名不匹配：请求头未被可信网关签发")


DEV_ENVS = frozenset({"dev", "development", "test", "local"})


def app_env() -> str:
    return (os.environ.get("APP_ENV") or "dev").strip().lower()


def mode_from_env() -> str:
    """Resolve the identity mode. Fail closed: signed unless explicitly opted out.

    Signed is the default at every APP_ENV. Trusted-gateway mode trusts whatever
    x-iam-* headers arrive, so one misconfigured or bypassed gateway would let a
    client self-report org_admin. It therefore needs two independent opt-ins:
    IAM_MODE=trusted_gateway set explicitly, and a development APP_ENV. Anything
    else is refused with 401 before business data is read.
    """
    mode = (os.environ.get("IAM_MODE") or "").strip().lower()
    if not mode:
        return MODE_SIGNED
    if mode == MODE_SIGNED:
        return MODE_SIGNED
    if mode == MODE_TRUSTED:
        if app_env() not in DEV_ENVS:
            raise Unauthenticated(
                "非开发环境不接受未签名的身份头，请设置 IAM_MODE=signed 并提供 IAM_SHARED_SECRET",
                details={"app_env": app_env(), "required_mode": MODE_SIGNED},
            )
        return MODE_TRUSTED
    raise Unauthenticated(f"未知 IAM_MODE {mode}", details={"allowed": [MODE_SIGNED, MODE_TRUSTED]})


def identity_from_headers(headers: Mapping[str, str]) -> Identity:
    # Mapping lookups are case-insensitive for Starlette Headers, plain dicts are not.
    lowered = {str(k).lower(): v for k, v in headers.items()}
    mode = mode_from_env()
    if mode == MODE_SIGNED:
        secret = os.environ.get("IAM_SHARED_SECRET") or ""
        if not secret:
            raise Unauthenticated("签名模式已启用但未配置 IAM_SHARED_SECRET", details={"mode": mode})
        verify_signature(lowered, secret)
    # mode_from_env already rejected everything that is not signed or trusted.

    user_id = _uuid_header(lowered, H_USER)
    org_id = _uuid_header(lowered, H_ORG)
    site_id = _uuid_header(lowered, H_SITE)
    if user_id is None or org_id is None or site_id is None:  # pragma: no cover - guarded by required=True
        raise Unauthenticated("缺少必要的身份头")
    role = (lowered.get(H_ROLE) or "").strip().lower()
    if not role:
        raise Unauthenticated("缺少身份头 " + H_ROLE)
    if role not in VALID_ROLES:
        raise Unauthenticated(f"未知角色 {role}", details={"allowed": sorted(VALID_ROLES)})
    managed_raw = (lowered.get(H_SITES) or "").strip()
    managed: list[uuid.UUID] = []
    for chunk in managed_raw.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        try:
            managed.append(uuid.UUID(chunk))
        except ValueError as exc:
            raise Unauthenticated("身份头 " + H_SITES + " 含非法 UUID") from exc
    if site_id not in managed:
        managed.append(site_id)
    return Identity(
        user_id=user_id,
        role=role,
        org_id=org_id,
        site_id=site_id,
        managed_site_ids=tuple(dict.fromkeys(managed)),
        display_name=(lowered.get(H_NAME) or "").strip(),
    )
