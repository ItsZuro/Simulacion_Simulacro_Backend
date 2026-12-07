from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import require_training_key
from app.schemas.training_sync import TrainingSync, SyncResponse
from app.schemas.evaluation import EvaluationResponse
from app.services.training_sync import TrainingSyncService
from app.services.evaluation import EvaluationService

router = APIRouter(prefix="/api/v1", tags=["Unity Sync"], dependencies=[Depends(require_training_key)])


@router.post("/training-sync", response_model=SyncResponse, status_code=201)
def sync_training(data: TrainingSync, response: Response, db: Session = Depends(get_db)):
    result = TrainingSyncService(db).sync(data)
    if result.replayed:
        response.status_code = 200
    return result


@router.post("/training-sync/{session_id}/evaluation", response_model=EvaluationResponse, status_code=201)
def evaluate_training(session_id: UUID, response: Response, db: Session = Depends(get_db)):
    if not settings.UNITY_AUTO_EVALUATE:
        raise HTTPException(403, "Evaluacion desde Unity desactivada")
    result, status = EvaluationService(db).generate(session_id)
    response.status_code = status
    return result
