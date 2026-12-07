from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.simulation_event import SimulationEvent


class EventRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, event_id: UUID):
        return self.db.get(SimulationEvent, event_id)

    def create(self, session_id: UUID, data):
        event = SimulationEvent(
            id=data.event_id, session_id=session_id,
            event_type=data.event_type, elapsed_seconds=data.elapsed_seconds,
            event_data=data.event_data,
        )
        self.db.add(event)
        self.db.flush()
        return event

    def list_for_session(self, session_id: UUID, limit: int, offset: int):
        statement = (
            select(SimulationEvent)
            .where(SimulationEvent.session_id == session_id)
            .order_by(SimulationEvent.elapsed_seconds, SimulationEvent.created_at, SimulationEvent.id)
            .limit(limit).offset(offset)
        )
        return list(self.db.scalars(statement))
