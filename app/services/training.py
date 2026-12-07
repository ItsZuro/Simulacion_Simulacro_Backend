from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.repositories.training import TrainingRepository
from app.schemas.training import (
    ParticipantCreate,
    SessionCreate,
    SessionFinish,
)


class TrainingService:

    def __init__(self, db: Session):
        self.db = db
        self.repository = TrainingRepository(db)

    def create_participant(self, data: ParticipantCreate):
        participant = self.repository.create_participant(
            alias=data.alias
        )

        self.db.commit()
        self.db.refresh(participant)

        return participant

    def list_participants(self, limit: int, offset: int):
        return self.repository.list_participants(limit, offset)

    def create_session(self, data: SessionCreate):
        participant = self.repository.get_participant(
            data.participant_id
        )

        if participant is None:
            raise HTTPException(
                status_code=404,
                detail="Participante no encontrado",
            )

        session = self.repository.create_session(
            data.model_dump()
        )

        self.db.commit()
        self.db.refresh(session)

        return session

    def list_sessions(self, limit: int, offset: int):
        return self.repository.list_sessions(limit, offset)

    def get_session(self, session_id: UUID):
        session = self.repository.get_session(session_id)

        if session is None:
            raise HTTPException(
                status_code=404,
                detail="Simulación no encontrada",
            )

        return session

    def finish_session(
        self,
        session_id: UUID,
        data: SessionFinish,
    ):
        session = self.repository.get_session_for_update(
            session_id
        )

        if session is None:
            raise HTTPException(
                status_code=404,
                detail="Simulación no encontrada",
            )

        if session.status != "in_progress":
            raise HTTPException(
                status_code=409,
                detail="La simulación ya ha finalizado",
            )

        session.status = data.status
        session.evacuation_time = data.evacuation_time
        session.finished_at = datetime.now(timezone.utc)

        self.db.commit()
        self.db.refresh(session)

        return session
