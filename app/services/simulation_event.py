from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.repositories.simulation_event import EventRepository
from app.repositories.training import TrainingRepository
from app.schemas.simulation_event import EventCreate


class EventService:
    def __init__(self, db: Session):
        self.db = db
        self.events = EventRepository(db)
        self.training = TrainingRepository(db)

    @staticmethod
    def replay(event, session_id, data):
        if (
            event.session_id != session_id
            or event.event_type != data.event_type
            or event.elapsed_seconds != data.elapsed_seconds
            or event.event_data != data.event_data
        ):
            raise HTTPException(409, "El identificador del evento ya fue utilizado")
        return event, False

    def create(self, session_id: UUID, data: EventCreate):
        # The same row lock is used by TrainingService.finish_session.
        session = self.training.get_session_for_update(session_id)
        if session is None:
            raise HTTPException(404, "Simulacion no encontrada")
        existing = self.events.get(data.event_id)
        if existing is not None:
            return self.replay(existing, session_id, data)
        if session.status != "in_progress":
            raise HTTPException(409, "La simulacion ya ha finalizado")
        try:
            event = self.events.create(session_id, data)
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            existing = self.events.get(data.event_id)
            if existing is not None:
                return self.replay(existing, session_id, data)
            raise
        self.db.refresh(event)
        return event, True

    def list_for_session(self, session_id: UUID, limit: int, offset: int):
        if self.training.get_session(session_id) is None:
            raise HTTPException(404, "Simulacion no encontrada")
        return self.events.list_for_session(session_id, limit, offset)
