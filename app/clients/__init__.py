"""Upstream interface stubs (S2-CRM, S5-SAI, S2-IAM)."""

from .consent import (  # noqa: F401
    ENDPOINT_CONSENT_REGISTER,
    ConsentRegistrationClient,
    count_consent_registration_calls,
)
from .crm import CrmClient, CrmConsent, CrmVisit  # noqa: F401
from .sai import (  # noqa: F401
    ENDPOINT_LEAD_ASSESS,
    ENDPOINT_VISIT_MINUTES,
    TASK_LEAD_ASSESS,
    TASK_VISIT_MINUTES,
    SaiClient,
    StartedTask,
)
