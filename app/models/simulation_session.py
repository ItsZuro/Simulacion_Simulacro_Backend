from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SimulationSession(Base):
    __tablename__ = "simulation_sessions"

    __table_args__ = (
        CheckConstraint(
            "modality IN ('desktop', 'vr', 'ar')",
            name="ck_session_modality",
        ),
        CheckConstraint(
            "emergency_type IN ('earthquake', 'fire')",
            name="ck_session_emergency",
        ),
        CheckConstraint(
            "status IN ('in_progress', 'completed', 'failed', 'abandoned')",
            name="ck_session_status",
        ),
        CheckConstraint(
            "evacuation_time IS NULL OR evacuation_time >= 0",
            name="ck_session_time",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
    )

    participant_id: Mapped[UUID] = mapped_column(
        ForeignKey("participants.id"),
        nullable=False,
        index=True,
    )

    modality: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    emergency_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    magnitude: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="in_progress",
        server_default="in_progress",
    )

    evacuation_time: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )