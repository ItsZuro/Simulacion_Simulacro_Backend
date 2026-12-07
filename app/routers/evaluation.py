from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_evaluation_key
from app.schemas.evaluation import EvaluationResponse
from app.services.evaluation import EvaluationService

router = APIRouter(
    prefix="/api/v1", tags=["AI Evaluations"],
    dependencies=[Depends(require_evaluation_key)],
)


@router.post(
    "/sessions/{session_id}/evaluation",
    response_model=EvaluationResponse, status_code=201,
    responses={200: {"model": EvaluationResponse}, 202: {"model": EvaluationResponse}},
)
def generate_evaluation(session_id: UUID, response: Response, db: Session = Depends(get_db)):
    result, status = EvaluationService(db).generate(session_id)
    response.status_code = status
    return result


@router.get("/sessions/{session_id}/evaluation", response_model=EvaluationResponse)
def get_evaluation(session_id: UUID, db: Session = Depends(get_db)):
    return EvaluationService(db).get(session_id)
