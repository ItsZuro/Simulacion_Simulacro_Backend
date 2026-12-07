import os
from uuid import uuid4

# Never use Neon or real credentials in these isolated tests.
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///./cebe_unused_test.db"
os.environ["APP_ENV"] = "test"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite+pysqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    def override():
        with Session() as db:
            yield db
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def start_session(client):
    participant = client.post("/api/v1/participants", json={"alias": "Jugador_01"})
    assert participant.status_code == 201
    session = client.post("/api/v1/sessions", json={
        "participant_id": participant.json()["id"], "modality": "vr",
        "emergency_type": "earthquake", "magnitude": 6.0,
    })
    assert session.status_code == 201
    return "/api/v1/sessions/" + session.json()["id"]


def event():
    return {"event_id": str(uuid4()), "event_type": "route_blocked",
            "elapsed_seconds": 12.5, "event_data": {"reason": "debris"}}


def test_event_lifecycle(client):
    path = start_session(client)
    data = event()
    first = client.post(path + "/events", json=data)
    assert first.status_code == 201
    replay = client.post(path + "/events", json=data)
    assert replay.status_code == 200
    assert first.json()["id"] == replay.json()["id"]
    assert len(client.get(path + "/events").json()) == 1
    assert client.post(path + "/events", json={**data, "elapsed_seconds": 99}).status_code == 409
    finished = client.patch(path + "/finish", json={"status": "completed", "evacuation_time": 28.6})
    assert finished.status_code == 200
    assert client.post(path + "/events", json=event()).status_code == 409
    assert client.post(path + "/events", json=data).status_code == 200


def test_invalid_event(client):
    path = start_session(client)
    assert client.post(path + "/events", json={**event(), "elapsed_seconds": -1}).status_code == 422
    assert client.post(path + "/events", json={**event(), "event_type": "unknown"}).status_code == 422
    assert client.post(path + "/events", json={**event(), "event_data": {"text": "x" * 9000}}).status_code == 422
    assert client.post(f"/api/v1/sessions/{uuid4()}/events", json=event()).status_code == 404


def test_event_id_cannot_be_reused_across_sessions(client):
    first, second = start_session(client), start_session(client)
    data = event()
    assert client.post(first + "/events", json=data).status_code == 201
    assert client.post(second + "/events", json=data).status_code == 409
