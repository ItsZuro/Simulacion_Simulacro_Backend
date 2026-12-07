import hmac
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.schemas.evaluation import EvaluationResponse
from app.services.evaluation import EvaluationService

header = APIKeyHeader(name="X-Evaluation-Key", auto_error=False)


def require_evaluation_key(key: str | None = Depends(header)):
    if not settings.EVALUATION_API_KEY:
        raise HTTPException(503, "Acceso al evaluador no configurado")
    if key is None or not hmac.compare_digest(key.encode(), settings.EVALUATION_API_KEY.encode()):
        raise HTTPException(401, "Credencial de evaluacion invalida")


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
