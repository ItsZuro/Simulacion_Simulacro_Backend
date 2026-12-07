from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.participant import Participant
from app.models.simulation_session import SimulationSession


class TrainingRepository:

    def __init__(self, db: Session):
        self.db = db

    def create_participant(self, alias: str):
        participant = Participant(alias=alias)

        self.db.add(participant)
        self.db.flush()

        return participant

    def get_participant(self, participant_id: UUID):
        return self.db.get(Participant, participant_id)

    def list_participants(self, limit: int, offset: int):
        statement = (
            select(Participant)
            .order_by(Participant.created_at.desc())
            .limit(limit)
            .offset(offset)
        )

        return list(self.db.scalars(statement).all())

    def create_session(self, data: dict):
        session = SimulationSession(**data)

        self.db.add(session)
        self.db.flush()

        return session

    def get_session(self, session_id: UUID):
        return self.db.get(SimulationSession, session_id)

    def get_session_for_update(self, session_id: UUID):
        statement = (
            select(SimulationSession)
            .where(SimulationSession.id == session_id)
            .with_for_update()
        )

        return self.db.scalar(statement)

    def list_sessions(self, limit: int, offset: int):
        statement = (
            select(SimulationSession)
            .order_by(SimulationSession.started_at.desc())
            .limit(limit)
            .offset(offset)
        )

        return list(self.db.scalars(statement).all())
