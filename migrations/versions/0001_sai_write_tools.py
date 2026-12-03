"""sai write tools: crm_lead, crm_visit, crm_object_editor, crm_recording_consent,
sai_task, sai_tool_call, sai_upstream_call, sai_consent_registration_call

Revision ID: 0001_sai_write_tools
Revises:
Create Date: 2026-12-03

Every business table carries the platform column set: id(UUID), org_id, site_id,
created_at, created_by, updated_at, deleted_at (soft delete).
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_sai_write_tools"
down_revision = None
branch_labels = None
depends_on = None

COMMON = [
    sa.Column("id", sa.Uuid(), primary_key=True),
    sa.Column("org_id", sa.Uuid(), nullable=False),
    sa.Column("site_id", sa.Uuid(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("created_by", sa.Uuid(), nullable=True),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
]


def upgrade() -> None:
    op.create_table(
        "crm_lead",
        *COMMON,
        sa.Column("company_name", sa.String(120), nullable=False),
        sa.Column("grade", sa.String(1), nullable=False, server_default="C"),
        sa.Column("stage", sa.String(32), nullable=False, server_default="new"),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("next_action", sa.String(200), nullable=False, server_default=""),
    )
    op.create_index("ix_lead_org_site", "crm_lead", ["org_id", "site_id"])

    op.create_table(
        "crm_visit",
        *COMMON,
        sa.Column("lead_id", sa.Uuid(), sa.ForeignKey("crm_lead.id"), nullable=False),
        sa.Column("title", sa.String(120), nullable=False, server_default=""),
        sa.Column("visited_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
    )
    op.create_index("ix_visit_lead", "crm_visit", ["lead_id"])

    op.create_table(
        "crm_object_editor",
        *COMMON,
        sa.Column("object_type", sa.String(16), nullable=False),
        sa.Column("object_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.UniqueConstraint("object_type", "object_id", "user_id", name="uq_object_editor"),
    )
    op.create_index("ix_object_editor_user", "crm_object_editor", ["user_id"])

    op.create_table(
        "crm_recording_consent",
        *COMMON,
        sa.Column("visit_id", sa.Uuid(), sa.ForeignKey("crm_visit.id"), nullable=False),
        sa.Column("consent_type", sa.String(24), nullable=False, server_default="recording"),
        sa.Column("status", sa.String(16), nullable=False, server_default="registered"),
        sa.Column("registered_by", sa.Uuid(), nullable=True),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_consent_visit_type", "crm_recording_consent", ["visit_id", "consent_type"])

    op.create_table(
        "sai_task",
        *COMMON,
        sa.Column("task_id", sa.String(40), nullable=False, unique=True),
        sa.Column("task_kind", sa.String(32), nullable=False),
        sa.Column("object_type", sa.String(16), nullable=False),
        sa.Column("object_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(16), nullable=False, server_default="recording"),
        sa.Column("status", sa.String(16), nullable=False, server_default="in_progress"),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
    )
    op.create_index("ix_task_object_status", "sai_task", ["object_type", "object_id", "status"])

    op.create_table(
        "sai_tool_call",
        *COMMON,
        sa.Column("call_id", sa.String(40), nullable=False, unique=True),
        sa.Column("tool_name", sa.String(64), nullable=False),
        sa.Column("state", sa.String(24), nullable=False),
        sa.Column("outcome", sa.String(48), nullable=False, server_default=""),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("object_type", sa.String(16), nullable=False, server_default=""),
        sa.Column("object_id", sa.Uuid(), nullable=True),
        sa.Column("arguments_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("task_id", sa.String(40), nullable=True),
    )
    op.create_index("ix_tool_call_user", "sai_tool_call", ["user_id"])

    op.create_table(
        "sai_upstream_call",
        *COMMON,
        sa.Column("endpoint", sa.String(80), nullable=False),
        sa.Column("task_kind", sa.String(32), nullable=False),
        sa.Column("object_type", sa.String(16), nullable=False),
        sa.Column("object_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.String(40), nullable=True),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
    )

    op.create_table(
        "sai_consent_registration_call",
        *COMMON,
        sa.Column("visit_id", sa.Uuid(), nullable=False),
        sa.Column("outcome", sa.String(48), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_table("sai_consent_registration_call")
    op.drop_table("sai_upstream_call")
    op.drop_index("ix_tool_call_user", table_name="sai_tool_call")
    op.drop_table("sai_tool_call")
    op.drop_index("ix_task_object_status", table_name="sai_task")
    op.drop_table("sai_task")
    op.drop_index("ix_consent_visit_type", table_name="crm_recording_consent")
    op.drop_table("crm_recording_consent")
    op.drop_index("ix_object_editor_user", table_name="crm_object_editor")
    op.drop_table("crm_object_editor")
    op.drop_index("ix_visit_lead", table_name="crm_visit")
    op.drop_table("crm_visit")
    op.drop_index("ix_lead_org_site", table_name="crm_lead")
    op.drop_table("crm_lead")
