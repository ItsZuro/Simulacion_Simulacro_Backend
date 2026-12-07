"""Create AI evaluations and persistent daily quota.

Revision ID: 6fd018e2b901
Revises: 9c8e42b71a06
"""
from alembic import op
import sqlalchemy as sa

revision = "6fd018e2b901"
down_revision = "9c8e42b71a06"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_evaluations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("simulation_sessions.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("analysis", sa.Text(), nullable=True),
        sa.Column("recommendations", sa.JSON(), nullable=True),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("prompt_version", sa.String(20), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'completed', 'failed')", name="ck_ai_status"),
        sa.CheckConstraint("score BETWEEN 0 AND 100", name="ck_ai_score"),
    )
    op.create_table(
        "ai_usage_daily",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("requests", sa.Integer(), nullable=False),
        sa.CheckConstraint("requests >= 0", name="ck_ai_usage_requests"),
    )


def downgrade():
    op.drop_table("ai_usage_daily")
    op.drop_table("ai_evaluations")
