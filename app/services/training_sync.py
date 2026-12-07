from datetime import timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError

from app.models.participant import Participant
from app.models.simulation_session import SimulationSession
from app.models.simulation_event import SimulationEvent
from app.schemas.training_sync import TrainingSync, SyncResponse


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class TrainingSyncService:
    def __init__(self, db):
        self.db = db

    def sync(self, data: TrainingSync):
        magnitude = data.magnitude if data.emergency_type == "earthquake" else None
        insert = {"postgresql": pg_insert, "sqlite": sqlite_insert}[self.db.get_bind().dialect.name]
        try:
            self.db.execute(insert(Participant).values(id=data.participant_id, alias=data.alias)
                            .on_conflict_do_nothing(index_elements=[Participant.id]))
            participant = self.db.scalar(select(Participant).where(Participant.id == data.participant_id).with_for_update())
            if participant.alias != data.alias:
                raise HTTPException(409, "El participante ya tiene otro alias")
            existing = self.db.get(SimulationSession, data.session_id)
            if existing is not None:
                events = list(self.db.scalars(select(SimulationEvent).where(SimulationEvent.session_id == existing.id)))
                old_events = {e.id: (e.event_type, e.elapsed_seconds, e.event_data) for e in events}
                new_events = {e.event_id: (e.event_type, e.elapsed_seconds, e.event_data) for e in data.events}
                if (
                    existing.participant_id != data.participant_id
                    or existing.modality != data.modality
                    or existing.emergency_type != data.emergency_type
                    or existing.magnitude != magnitude
                    or existing.status != data.status
                    or existing.evacuation_time != data.evacuation_time
                    or utc(existing.started_at) != utc(data.started_at)
                    or existing.finished_at is None
                    or utc(existing.finished_at) != utc(data.finished_at)
                    or old_events != new_events
                ):
                    raise HTTPException(409, "Identificador de simulacion ya utilizado")
                self.db.commit()
                return SyncResponse(session_id=data.session_id, status=data.status, events_count=len(events), replayed=True)
            self.db.add(SimulationSession(
                id=data.session_id, participant_id=data.participant_id, modality=data.modality,
                emergency_type=data.emergency_type, magnitude=magnitude, status=data.status,
                evacuation_time=data.evacuation_time, started_at=data.started_at, finished_at=data.finished_at,
            ))
            self.db.flush()
            self.db.add_all([
                SimulationEvent(id=e.event_id, session_id=data.session_id, event_type=e.event_type,
                                elapsed_seconds=e.elapsed_seconds, event_data=e.event_data)
                for e in data.events
            ])
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise HTTPException(409, "Identificador de participante, simulacion o evento en conflicto") from None
        return SyncResponse(session_id=data.session_id, status=data.status, events_count=len(data.events), replayed=False)
