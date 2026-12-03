"""Shared identity headers for the fictional test users."""

from __future__ import annotations

from app.seed import MANAGER, ORG_ID, SALES_1, SALES_2, SALES_3, SITE_A, SITE_B

SALES_HEADERS = {
    "x-iam-user-id": str(SALES_1),
    "x-iam-role": "sales",
    "x-iam-org-id": str(ORG_ID),
    "x-iam-site-id": str(SITE_A),
    "x-iam-managed-sites": str(SITE_A),
    "x-iam-display-name": "sales-a",
}

SALES2_HEADERS = {
    "x-iam-user-id": str(SALES_2),
    "x-iam-role": "sales",
    "x-iam-org-id": str(ORG_ID),
    "x-iam-site-id": str(SITE_B),
    "x-iam-managed-sites": str(SITE_B),
    "x-iam-display-name": "sales-b",
}

SALES3_HEADERS = {
    "x-iam-user-id": str(SALES_3),
    "x-iam-role": "sales",
    "x-iam-org-id": str(ORG_ID),
    "x-iam-site-id": str(SITE_A),
    "x-iam-managed-sites": str(SITE_A),
    "x-iam-display-name": "sales-c",
}

MANAGER_HEADERS = {
    "x-iam-user-id": str(MANAGER),
    "x-iam-role": "manager",
    "x-iam-org-id": str(ORG_ID),
    "x-iam-site-id": str(SITE_A),
    "x-iam-managed-sites": f"{SITE_A},{SITE_B}",
    "x-iam-display-name": "manager-c",
}
