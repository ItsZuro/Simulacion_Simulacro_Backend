from app.routers.training import router as training_router
from app.routers.simulation_event import router as event_router
from app.routers.evaluation import router as evaluation_router
from app.routers.training_sync import router as sync_router
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.database import engine
from app.core.security import validate_production_settings

validate_production_settings()


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "API REST para la gestión de entrenamientos, "
        "simulaciones de emergencia y evaluaciones "
        "mediante inteligencia artificial."
    ),
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(training_router)
app.include_router(event_router)
app.include_router(evaluation_router)
app.include_router(sync_router)


@app.get("/", tags=["General"])
def root():
    return {
        "message": "CEBE Backend API",
        "version": settings.APP_VERSION,
        "status": "online",
    }


@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "service": "cebe-backend",
    }


@app.get("/health/db", tags=["Health"])
def database_health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": engine.dialect.name,
            "connected": True,
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="No se pudo conectar a PostgreSQL",
        )