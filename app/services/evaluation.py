import json
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from openai import OpenAI

from app.core.config import settings
from app.models.evaluation import AIEvaluation
from app.prompts.evaluation import PROMPT_VERSION, SYSTEM_PROMPT
from app.repositories.evaluation import EvaluationRepository
from app.repositories.training import TrainingRepository
from app.schemas.evaluation import AIFeedback


def calculate_score(status: str, counts: dict) -> int:
    # Educational prototype rubric, not a certified safety score.
    if status != "completed":
        return 0
    return 100 - min(30, 10 * counts.get("damage_received", 0))


def generate_feedback(payload: dict):
    # Disable automatic retries: one reserved request = at most one SDK attempt.
    with OpenAI(api_key=settings.OPENAI_API_KEY, max_retries=0, timeout=30.0) as client:
        result = client.responses.parse(
            model=settings.OPENAI_MODEL,
            input=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False, allow_nan=False)},
            ],
            text_format=AIFeedback,
            max_output_tokens=700,
            store=False,
        )
    feedback = result.output_parsed
    if feedback is None or result.status != "completed":
        raise ValueError("Incomplete evaluation")
    if not feedback.analysis.strip() or len(feedback.analysis) > 1800:
        raise ValueError("Invalid analysis")
    if not 1 <= len(feedback.recommendations) <= 3 or any(
        not item.strip() or len(item) > 500 for item in feedback.recommendations
    ):
        raise ValueError("Invalid recommendations")
    usage = result.usage
    return feedback, usage.input_tokens if usage else None, usage.output_tokens if usage else None


class EvaluationService:
    def __init__(self, db):
        self.db = db
        self.repository = EvaluationRepository(db)
        self.training = TrainingRepository(db)

    def get(self, session_id: UUID):
        result = self.repository.get(session_id)
        if result is None:
            raise HTTPException(404, "Evaluacion no encontrada")
        return result

    def generate(self, session_id: UUID, account_id: UUID | None = None):
        session = self.training.get_session_for_update(session_id)
        if session is None:
            raise HTTPException(404, "Simulacion no encontrada")
        if session.status not in ("completed", "failed"):
            raise HTTPException(409, "La simulacion debe estar finalizada")
        evaluation = self.repository.get(session_id)
        if evaluation is not None and evaluation.status == "completed":
            return evaluation, 200
        now = datetime.now(timezone.utc)
        if evaluation is not None and evaluation.status == "pending":
            updated_at = evaluation.updated_at
            if updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=timezone.utc)
            if now - updated_at < timedelta(minutes=5):
                return evaluation, 202
        if not settings.OPENAI_API_KEY:
            raise HTTPException(503, "Evaluador IA no configurado")

        counts = self.repository.event_counts(session_id)
        sample = self.repository.event_sample(session_id)
        score = calculate_score(session.status, counts)
        payload = {
            "modality": session.modality,
            "emergency_type": session.emergency_type,
            "magnitude": session.magnitude,
            "status": session.status,
            "evacuation_time": session.evacuation_time,
            "score": score,
            "score_rule": "Completada: 100 menos 10 por evento de dano, maximo descuento 30. Fallida: 0.",
            "event_counts": counts,
            "events_sample": sample,
            "events_total": sum(counts.values()),
            "sample_truncated": len(sample) < sum(counts.values()),
        }
        if account_id is not None and not self.repository.reserve_account_request(account_id, now.date(), settings.AI_ACCOUNT_DAILY_LIMIT):
            self.db.rollback()
            raise HTTPException(429, "Limite diario de IA de la cuenta alcanzado")
        if not self.repository.reserve_request(now.date(), settings.AI_DAILY_LIMIT):
            self.db.rollback()
            raise HTTPException(429, "Limite diario de solicitudes IA alcanzado")
        attempt = uuid4()
        if evaluation is None:
            evaluation = AIEvaluation(session_id=session_id)
            self.db.add(evaluation)
        evaluation.attempt_id = attempt
        evaluation.status = "pending"
        evaluation.score = score
        evaluation.model = settings.OPENAI_MODEL
        evaluation.prompt_version = PROMPT_VERSION
        evaluation.updated_at = now
        evaluation.analysis = None
        evaluation.recommendations = None
        evaluation.input_tokens = None
        evaluation.output_tokens = None
        # Reserve both the attempt and quota before making any external call.
        self.db.commit()

        try:
            feedback, input_tokens, output_tokens = generate_feedback(payload)
        except Exception:
            # Do not expose provider errors or credentials to callers.
            self.training.get_session_for_update(session_id)
            self.db.expire_all()
            current = self.repository.get(session_id)
            if current is not None and current.attempt_id == attempt:
                current.status = "failed"
                current.updated_at = datetime.now(timezone.utc)
                self.db.commit()
            raise HTTPException(502, "No se pudo generar la evaluacion IA") from None

        self.training.get_session_for_update(session_id)
        self.db.expire_all()
        current = self.repository.get(session_id)
        if current is None or current.attempt_id != attempt:
            raise HTTPException(409, "El intento de evaluacion fue reemplazado")
        current.analysis = feedback.analysis
        current.recommendations = feedback.recommendations
        current.input_tokens = input_tokens
        current.output_tokens = output_tokens
        current.status = "completed"
        current.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(current)
        return current, 201
