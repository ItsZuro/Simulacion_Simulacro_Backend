from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ParticipantCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    alias: str = Field(min_length=2, max_length=80)


class ParticipantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    alias: str
    created_at: datetime


class SessionCreate(BaseModel):
    participant_id: UUID
    modality: Literal["desktop", "vr", "ar"]
    emergency_type: Literal["earthquake", "fire"]

    magnitude: float | None = Field(
        default=None,
        ge=4,
        le=12,
        allow_inf_nan=False,
    )

    @model_validator(mode="after")
    def validate_magnitude(self):
        if self.emergency_type == "earthquake":
            if self.magnitude is None:
                raise ValueError(
                    "El terremoto requiere una magnitud"
                )

        if self.emergency_type == "fire":
            if self.magnitude is not None:
                raise ValueError(
                    "Un incendio no requiere magnitud"
                )

        return self


class SessionFinish(BaseModel):
    status: Literal["completed", "failed", "abandoned"]

    evacuation_time: float | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False,
    )

    @model_validator(mode="after")
    def validate_result(self):
        if self.status == "completed":
            if self.evacuation_time is None:
                raise ValueError(
                    "Se requiere el tiempo de evacuación"
                )

        return self


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    participant_id: UUID
    modality: str
    emergency_type: str
    magnitude: float | None
    status: str
    evacuation_time: float | None
    started_at: datetime
    finished_at: datetime | None
