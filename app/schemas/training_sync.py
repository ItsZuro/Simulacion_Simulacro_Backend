from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.simulation_event import EventCreate


class TrainingSync(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    session_id: UUID
    participant_id: UUID
    alias: str = Field(min_length=2, max_length=80)
    modality: Literal["desktop", "vr"]
    emergency_type: Literal["earthquake", "fire"]
    magnitude: float = Field(ge=0, le=12, allow_inf_nan=False)
    status: Literal["completed", "failed", "abandoned"]
    evacuation_time: float = Field(ge=0, allow_inf_nan=False)
    started_at: datetime
    finished_at: datetime
    events: list[EventCreate] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_training(self):
        if self.emergency_type == "earthquake" and self.magnitude < 4:
            raise ValueError("Magnitud simulada fuera de rango")
        if self.emergency_type == "fire" and self.magnitude != 0:
            raise ValueError("Incendio debe enviar magnitud 0")
        if any(t.tzinfo is None or t.utcoffset() is None for t in (self.started_at, self.finished_at)):
            raise ValueError("Las fechas requieren zona horaria")
        if self.finished_at < self.started_at:
            raise ValueError("Fecha de fin anterior al inicio")
        if len({e.event_id for e in self.events}) != len(self.events):
            raise ValueError("Eventos duplicados")
        initial = "fire_started" if self.emergency_type == "fire" else "earthquake_started"
        if self.events[0].event_type != initial:
            raise ValueError("Falta el evento inicial")
        terminal = {"completed": "evacuation_completed", "failed": "evacuation_failed"}
        if self.status in terminal and self.events[-1].event_type != terminal[self.status]:
            raise ValueError("Falta el evento final")
        if any(a.elapsed_seconds > b.elapsed_seconds for a, b in zip(self.events, self.events[1:])):
            raise ValueError("Eventos fuera de orden")
        return self


class SyncResponse(BaseModel):
    session_id: UUID
    status: str
    events_count: int
    replayed: bool
