from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AIFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    analysis: str
    recommendations: list[str]


class EvaluationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    session_id: UUID
    status: str
    score: int
    analysis: str | None
    recommendations: list[str] | None
    model: str
    prompt_version: str
    input_tokens: int | None
    output_tokens: int | None
    created_at: datetime
    updated_at: datetime
