import hmac

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader

from app.core.config import settings

training_header = APIKeyHeader(name="X-Training-Key", scheme_name="TrainingKey", auto_error=False)
evaluation_header = APIKeyHeader(name="X-Evaluation-Key", scheme_name="EvaluationKey", auto_error=False)


def verify_key(provided: str | None, expected: str):
    if not expected:
        raise HTTPException(503, "Acceso no configurado")
    if provided is None or not hmac.compare_digest(provided.encode(), expected.encode()):
        raise HTTPException(401, "Credencial invalida")


def require_training_key(key: str | None = Depends(training_header)):
    verify_key(key, settings.TRAINING_API_KEY)


def require_evaluation_key(key: str | None = Depends(evaluation_header)):
    verify_key(key, settings.EVALUATION_API_KEY)


def validate_production_settings():
    if settings.APP_ENV.lower() != "production":
        return
    if settings.DEBUG:
        raise RuntimeError("DEBUG debe estar desactivado en produccion")
    if min(len(settings.TRAINING_API_KEY), len(settings.EVALUATION_API_KEY)) < 32:
        raise RuntimeError("Configurar claves privadas de al menos 32 caracteres")
    if settings.TRAINING_API_KEY == settings.EVALUATION_API_KEY:
        raise RuntimeError("Las claves de entrenamiento y evaluacion deben ser distintas")
    if "*" in settings.CORS_ORIGINS:
        raise RuntimeError("Configurar origenes CORS explicitos")
