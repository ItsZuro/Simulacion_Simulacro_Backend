import json
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

EventType = Literal[
    "earthquake_started", "fire_started", "route_blocked",
    "route_recalculated", "extinguisher_used", "fire_extinguished",
    "damage_received", "safe_zone_reached", "evacuation_completed",
    "evacuation_failed",
]


class EventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: UUID
    event_type: EventType
    elapsed_seconds: float = Field(ge=0, allow_inf_nan=False)
    event_data: dict[str, JsonValue] = Field(default_factory=dict)

    @field_validator("event_data")
    @classmethod
    def validate_payload(cls, value):
        try:
            size = len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8"))
        except (ValueError, RecursionError) as exc:
            raise ValueError("Datos del evento no validos") from exc
        if size > 8192:
            raise ValueError("event_data no debe superar 8192 bytes")
        return value


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    session_id: UUID
    event_type: EventType
    elapsed_seconds: float
    event_data: dict
    created_at: datetime
