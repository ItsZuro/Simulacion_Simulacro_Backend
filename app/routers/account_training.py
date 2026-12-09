from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.account_auth import current_account, current_training_account, require_admin, reserve
from app.core.config import settings
from app.core.database import get_db
from app.models.account import Account
from app.models.simulation_session import SimulationSession
from app.schemas.evaluation import EvaluationResponse
from app.schemas.simulation_event import EventResponse
from app.schemas.training import ParticipantResponse, SessionResponse
from app.schemas.training_sync import TrainingSync, SyncResponse
from app.services.evaluation import EvaluationService
from app.services.notifications import notify_training
from app.services.simulation_event import EventService
from app.services.training import TrainingService
from app.services.training_sync import TrainingSyncService

router = APIRouter(prefix="/api/v1", tags=["Account Trainings"])


def owned_session(db, account, session_id):
    session = db.get(SimulationSession, session_id)
    if session is None or session.participant_id != account.participant_id:
        raise HTTPException(404, "Simulacion no encontrada")
    return session


@router.get("/me/sessions", response_model=list[SessionResponse])
def my_sessions(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                account: Account = Depends(current_account), db: Session = Depends(get_db)):
    statement = (select(SimulationSession).where(SimulationSession.participant_id == account.participant_id)
                 .order_by(SimulationSession.started_at.desc(), SimulationSession.id).limit(limit).offset(offset))
    return list(db.scalars(statement))


@router.get("/me/sessions/{session_id}", response_model=SessionResponse)
def my_session(session_id: UUID, account: Account = Depends(current_account), db: Session = Depends(get_db)):
    return owned_session(db, account, session_id)


@router.get("/me/sessions/{session_id}/events", response_model=list[EventResponse])
def my_events(session_id: UUID, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
              account: Account = Depends(current_account), db: Session = Depends(get_db)):
    owned_session(db, account, session_id)
    return EventService(db).list_for_session(session_id, limit, offset)


@router.get("/me/sessions/{session_id}/evaluation", response_model=EvaluationResponse)
def my_evaluation(session_id: UUID, account: Account = Depends(current_account), db: Session = Depends(get_db)):
    owned_session(db, account, session_id)
    return EvaluationService(db).get(session_id)


@router.post("/me/training-sync", response_model=SyncResponse, status_code=201)
def sync(data: TrainingSync, response: Response, account: Account = Depends(current_training_account),
         db: Session = Depends(get_db)):
    if data.participant_id != account.participant_id or data.alias != account.username:
        raise HTTPException(403, "El entrenamiento no corresponde a la cuenta")
    reserve(db, "sync:" + str(account.id), 60, 20)
    result = TrainingSyncService(db).sync(data)
    if result.replayed:
        response.status_code = 200
    return result


@router.post("/me/sessions/{session_id}/evaluation", response_model=EvaluationResponse, status_code=201)
def evaluate(session_id: UUID, response: Response, background_tasks: BackgroundTasks, account: Account = Depends(current_training_account),
             db: Session = Depends(get_db)):
    session = owned_session(db, account, session_id)
    if not settings.AUTH_ACCOUNT_EVALUATION:
        raise HTTPException(403, "Evaluacion de cuentas desactivada")
    result, status = EvaluationService(db).generate(session_id, account_id=account.id)
    response.status_code = status
    if status == 201 and settings.N8N_WEBHOOK_URL and settings.N8N_WEBHOOK_SECRET:
        background_tasks.add_task(notify_training, {
            "session_id": str(session_id),
            "username": account.username,
            "modality": {"desktop": "PC", "vr": "VR", "ar": "AR"}.get(session.modality, session.modality),
            "emergency_type": {"earthquake": "Terremoto", "fire": "Incendio"}.get(session.emergency_type, session.emergency_type),
            "status": {"completed": "Completado", "failed": "Fallido"}.get(session.status, session.status),
            "duration_seconds": round(session.evacuation_time, 1) if session.evacuation_time is not None else None,
            "score": result.score,
        })
    return result


@router.get("/admin/participants", response_model=list[ParticipantResponse])
def participants(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                 admin: Account = Depends(require_admin), db: Session = Depends(get_db)):
    return TrainingService(db).list_participants(limit, offset)


@router.get("/admin/sessions", response_model=list[SessionResponse])
def sessions(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
             admin: Account = Depends(require_admin), db: Session = Depends(get_db)):
    return TrainingService(db).list_sessions(limit, offset)


@router.get("/admin/sessions/{session_id}", response_model=SessionResponse)
def session(session_id: UUID, admin: Account = Depends(require_admin), db: Session = Depends(get_db)):
    return TrainingService(db).get_session(session_id)


@router.get("/admin/sessions/{session_id}/events", response_model=list[EventResponse])
def events(session_id: UUID, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
           admin: Account = Depends(require_admin), db: Session = Depends(get_db)):
    return EventService(db).list_for_session(session_id, limit, offset)


@router.get("/admin/sessions/{session_id}/evaluation", response_model=EvaluationResponse)
def evaluation(session_id: UUID, admin: Account = Depends(require_admin), db: Session = Depends(get_db)):
    return EvaluationService(db).get(session_id)
