from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_training_key
from app.schemas.training import (
    ParticipantCreate,
    ParticipantResponse,
    SessionCreate,
    SessionFinish,
    SessionResponse,
)
from app.services.training import TrainingService


router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_training_key)])


@router.post(
    "/participants",
    response_model=ParticipantResponse,
    status_code=201,
    tags=["Participants"],
)
def create_participant(
    data: ParticipantCreate,
    db: Session = Depends(get_db),
):
    return TrainingService(db).create_participant(data)


@router.get(
    "/participants",
    response_model=list[ParticipantResponse],
    tags=["Participants"],
)
def list_participants(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return TrainingService(db).list_participants(limit, offset)


@router.post(
    "/sessions",
    response_model=SessionResponse,
    status_code=201,
    tags=["Simulation Sessions"],
)
def create_session(
    data: SessionCreate,
    db: Session = Depends(get_db),
):
    return TrainingService(db).create_session(data)


@router.get(
    "/sessions",
    response_model=list[SessionResponse],
    tags=["Simulation Sessions"],
)
def list_sessions(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return TrainingService(db).list_sessions(limit, offset)


@router.get(
    "/sessions/{session_id}",
    response_model=SessionResponse,
    tags=["Simulation Sessions"],
)
def get_session(
    session_id: UUID,
    db: Session = Depends(get_db),
):
    return TrainingService(db).get_session(session_id)


@router.patch(
    "/sessions/{session_id}/finish",
    response_model=SessionResponse,
    tags=["Simulation Sessions"],
)
def finish_session(
    session_id: UUID,
    data: SessionFinish,
    db: Session = Depends(get_db),
):
    return TrainingService(db).finish_session(
        session_id,
        data,
    )
