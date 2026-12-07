from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_training_key
from app.schemas.simulation_event import EventCreate, EventResponse
from app.services.simulation_event import EventService

router = APIRouter(prefix="/api/v1", tags=["Simulation Events"], dependencies=[Depends(require_training_key)])


@router.post(
    "/sessions/{session_id}/events",
    response_model=EventResponse,
    status_code=201,
    responses={200: {"model": EventResponse, "description": "Evento ya registrado"}},
)
def create_event(
    session_id: UUID, data: EventCreate, response: Response,
    db: Session = Depends(get_db),
):
    event, created = EventService(db).create(session_id, data)
    if not created:
        response.status_code = 200
    return event


@router.get("/sessions/{session_id}/events", response_model=list[EventResponse])
def list_events(
    session_id: UUID,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return EventService(db).list_for_session(session_id, limit, offset)
