"""create simulation events

Revision ID: 9c8e42b71a06
Revises: e246039107b4
"""
from alembic import op
import sqlalchemy as sa

revision = "9c8e42b71a06"
down_revision = "e246039107b4"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "simulation_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("simulation_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("elapsed_seconds", sa.Float(), nullable=False),
        sa.Column("event_data", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("elapsed_seconds >= 0", name="ck_event_elapsed"),
    )
    op.create_index("ix_simulation_events_session_elapsed", "simulation_events", ["session_id", "elapsed_seconds"])


def downgrade():
    op.drop_index("ix_simulation_events_session_elapsed", table_name="simulation_events")
    op.drop_table("simulation_events")
