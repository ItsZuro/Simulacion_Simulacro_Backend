import os
from uuid import uuid4

# Never use Neon or real credentials in these isolated tests.
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///./cebe_unused_test.db"
os.environ["APP_ENV"] = "test"
os.environ["TRAINING_API_KEY"] = "test-training-key"
os.environ["OPENAI_API_KEY"] = ""
os.environ["EVALUATION_API_KEY"] = ""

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
        with TestClient(app, headers={"X-Training-Key": "test-training-key"}) as test_client:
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


@pytest.fixture
def evaluator(monkeypatch):
    from app.core.config import settings
    from app.schemas.evaluation import AIFeedback
    from app.services import evaluation
    calls = []
    def fake_feedback(payload):
        calls.append(payload)
        return AIFeedback(analysis="Evacuacion registrada.", recommendations=["Practicar rutas seguras."]), 100, 25
    monkeypatch.setattr(settings, "EVALUATION_API_KEY", "test-secret")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "fake-key")
    monkeypatch.setattr(settings, "AI_DAILY_LIMIT", 1)
    monkeypatch.setattr(evaluation, "generate_feedback", fake_feedback)
    return calls


def test_evaluation_quota_and_reuse(client, evaluator):
    headers = {"X-Evaluation-Key": "test-secret"}
    first = start_session(client)
    assert client.post(first + "/evaluation", headers=headers).status_code == 409
    assert client.post(first + "/evaluation").status_code == 401
    assert client.post(first + "/events", json={**event(), "event_type": "damage_received"}).status_code == 201
    assert client.patch(first + "/finish", json={"status": "completed", "evacuation_time": 30}).status_code == 200
    result = client.post(first + "/evaluation", headers=headers)
    assert result.status_code == 201
    assert result.json()["score"] == 90
    assert result.json()["input_tokens"] == 100
    assert client.post(first + "/evaluation", headers=headers).status_code == 200
    assert client.get(first + "/evaluation", headers=headers).json()["id"] == result.json()["id"]
    second = start_session(client)
    assert client.patch(second + "/finish", json={"status": "failed"}).status_code == 200
    assert client.post(second + "/evaluation", headers=headers).status_code == 429
    assert len(evaluator) == 1


def test_failed_provider_attempt_counts(client, evaluator, monkeypatch):
    from app.services import evaluation
    def fail(payload):
        raise RuntimeError("provider error")
    monkeypatch.setattr(evaluation, "generate_feedback", fail)
    headers = {"X-Evaluation-Key": "test-secret"}
    path = start_session(client)
    assert client.patch(path + "/finish", json={"status": "failed"}).status_code == 200
    assert client.post(path + "/evaluation", headers=headers).status_code == 502
    assert client.get(path + "/evaluation", headers=headers).json()["status"] == "failed"
    assert client.post(path + "/evaluation", headers=headers).status_code == 429


def test_training_authentication(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/participants", headers={"X-Training-Key": ""}).status_code == 401
    assert client.get("/api/v1/participants", headers={"X-Training-Key": "invalid"}).status_code == 401
    assert client.get("/api/v1/participants").status_code == 200


def test_training_key_unconfigured(client, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "TRAINING_API_KEY", "")
    assert client.get("/api/v1/participants").status_code == 503


def sync_payload():
    return {
        "session_id": str(uuid4()), "participant_id": str(uuid4()), "alias": "Unity_01",
        "modality": "vr", "emergency_type": "earthquake", "magnitude": 10.0,
        "status": "completed", "evacuation_time": 28.6,
        "started_at": "2026-12-06T20:00:00Z", "finished_at": "2026-12-06T20:01:00Z",
        "events": [
            {**event(), "event_type": "earthquake_started", "elapsed_seconds": 0},
            {**event(), "event_type": "evacuation_completed", "elapsed_seconds": 60},
        ],
    }


def test_unity_sync(client, evaluator, monkeypatch):
    from app.core.config import settings
    data = sync_payload()
    response = client.post("/api/v1/training-sync", json=data)
    assert response.status_code == 201, response.text
    assert client.post("/api/v1/training-sync", json=data).status_code == 200
    assert client.post("/api/v1/training-sync", json={**data, "evacuation_time": 99}).status_code == 409
    path = "/api/v1/sessions/" + data["session_id"]
    assert client.get(path).json()["magnitude"] == 10
    assert len(client.get(path + "/events").json()) == 2
    url = "/api/v1/training-sync/" + data["session_id"] + "/evaluation"
    monkeypatch.setattr(settings, "UNITY_AUTO_EVALUATE", False)
    assert client.post(url).status_code == 403
    monkeypatch.setattr(settings, "UNITY_AUTO_EVALUATE", True)
    assert client.post(url).status_code == 201
    assert client.post(url).status_code == 200
    assert len(evaluator) == 1


def test_unity_fire_and_invalid_payload(client):
    data = sync_payload()
    data["emergency_type"] = "fire"
    data["magnitude"] = 0
    data["events"][0]["event_type"] = "fire_started"
    assert client.post("/api/v1/training-sync", json=data).status_code == 201
    assert client.get("/api/v1/sessions/" + data["session_id"]).json()["magnitude"] is None
    invalid = sync_payload()
    invalid["events"] = invalid["events"][:1]
    assert client.post("/api/v1/training-sync", json=invalid).status_code == 422
    assert client.post("/api/v1/training-sync", json=sync_payload(), headers={"X-Training-Key": ""}).status_code == 401


@pytest.fixture
def account_config(monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "AUTH_JWT_SECRET", "test-auth-secret-" + "x" * 40)
    monkeypatch.setattr(settings, "AUTH_PUBLIC_REGISTRATION", True)
    monkeypatch.setattr(settings, "AUTH_ACCOUNT_EVALUATION", True)
    monkeypatch.setattr(settings, "AI_ACCOUNT_DAILY_LIMIT", 1)
    return settings


def register_and_login(client, username):
    credentials = {"username": username, "password": "a-strong-test-password"}
    registered = client.post("/api/v1/auth/register", json=credentials)
    assert registered.status_code == 201, registered.text
    assert registered.json()["role"] == "participant"
    assert "password_hash" not in registered.json()
    response = client.post("/api/v1/auth/login", json=credentials)
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    assert response.headers["Cache-Control"] == "no-store"
    return response.json()["account"], {"Authorization": "Bearer " + token, "X-Training-Key": ""}


def test_account_registration_login_and_revocation(client, account_config):
    account_config.AUTH_PUBLIC_REGISTRATION = False
    assert client.post("/api/v1/auth/register", json={"username": "tester", "password": "a-strong-test-password"}).status_code == 403
    account_config.AUTH_PUBLIC_REGISTRATION = True
    injected = client.post("/api/v1/auth/register", json={"username": "tester", "password": "a-strong-test-password", "role": "admin"})
    assert injected.status_code == 422
    assert "a-strong-test-password" not in injected.text
    account, headers = register_and_login(client, "Tester")
    assert account["username"] == "tester"
    assert client.post("/api/v1/auth/register", json={"username": "tester", "password": "a-strong-test-password"}).status_code == 409
    assert client.post("/api/v1/auth/login", json={"username": "tester", "password": "incorrect"}).status_code == 401
    assert client.get("/api/v1/auth/me", headers=headers).json()["id"] == account["id"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer broken"}).status_code == 401
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_account_training_isolation(client, account_config, evaluator, monkeypatch):
    first, first_headers = register_and_login(client, "first")
    second, second_headers = register_and_login(client, "second")
    data = sync_payload()
    data.update(participant_id=first["participant_id"], alias=first["username"])
    sync = "/api/v1/me/training-sync"
    assert client.post(sync, json=data, headers=second_headers).status_code == 403
    assert client.post(sync, json=data, headers=first_headers).status_code == 201
    assert client.post(sync, json=data, headers=first_headers).status_code == 200
    path = "/api/v1/me/sessions/" + data["session_id"]
    assert client.get("/api/v1/me/sessions", headers=first_headers).json()[0]["id"] == data["session_id"]
    assert client.get("/api/v1/me/sessions", headers=second_headers).json() == []
    for suffix in ("", "/events", "/evaluation"):
        assert client.get(path + suffix, headers=second_headers).status_code == 404
    assert client.post(path + "/evaluation", headers=second_headers).status_code == 404
    assert client.get("/api/v1/admin/sessions", headers=first_headers).status_code == 403
    monkeypatch.setattr(account_config, "AI_DAILY_LIMIT", 2)
    assert client.post(path + "/evaluation", headers=first_headers).status_code == 201
    assert client.post(path + "/evaluation", headers=first_headers).status_code == 200
    second_data = sync_payload()
    second_data.update(participant_id=first["participant_id"], alias=first["username"])
    assert client.post(sync, json=second_data, headers=first_headers).status_code == 201
    assert client.post("/api/v1/me/sessions/" + second_data["session_id"] + "/evaluation", headers=first_headers).status_code == 429
    third = sync_payload()
    third.update(participant_id=second["participant_id"], alias=second["username"])
    assert client.post(sync, json=third, headers=second_headers).status_code == 201
    assert client.post("/api/v1/me/sessions/" + third["session_id"] + "/evaluation", headers=second_headers).status_code == 201
    assert len(evaluator) == 2


def test_admin_and_login_rate_limit(client, account_config):
    from app.core.account_auth import create_account
    from app.core.database import get_db
    from app.main import app

    generator = app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        create_account(db, "operator", "a-strong-admin-password", "admin")
    finally:
        generator.close()
    login = client.post("/api/v1/auth/login", json={"username": "operator", "password": "a-strong-admin-password"})
    assert login.status_code == 200
    headers = {"Authorization": "Bearer " + login.json()["access_token"], "X-Training-Key": ""}
    assert login.json()["account"]["role"] == "admin"
    assert client.get("/api/v1/admin/participants", headers=headers).status_code == 200
    assert client.get("/api/v1/admin/sessions", headers=headers).status_code == 200
    for _ in range(8):
        assert client.post("/api/v1/auth/login", json={"username": "unknown", "password": "incorrect"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "unknown", "password": "incorrect"}).status_code == 429


def test_game_token_isolation_and_revocation(client, account_config, evaluator):
    from app.core.account_auth import create_account
    generator = client.app.dependency_overrides[get_db]()
    db = next(generator)
    try:
        create_account(db, "gameadmin", "a-strong-admin-password", "admin")
    finally:
        generator.close()
    login = client.post("/api/v1/auth/login", json={"username": "gameadmin", "password": "a-strong-admin-password"})
    assert login.status_code == 200
    account = login.json()["account"]
    parent = {"Authorization": "Bearer " + login.json()["access_token"], "X-Training-Key": ""}
    grant = client.post("/api/v1/auth/game-token", headers=parent)
    assert grant.status_code == 200
    assert grant.headers["Cache-Control"] == "no-store"
    assert grant.json()["participant_id"] == account["participant_id"]
    assert grant.json()["access_token"] != login.json()["access_token"]
    game = {"Authorization": "Bearer " + grant.json()["access_token"], "X-Training-Key": ""}
    for route in ("/api/v1/auth/me", "/api/v1/admin/sessions", "/api/v1/me/sessions"):
        assert client.get(route, headers=game).status_code == 401
    assert client.post("/api/v1/auth/game-token", headers=game).status_code == 401
    assert client.post("/api/v1/auth/logout", headers=game).status_code == 401
    data = sync_payload()
    assert client.post("/api/v1/me/training-sync", json=data, headers=game).status_code == 403
    data.update(participant_id=account["participant_id"], alias=account["username"])
    assert client.post("/api/v1/me/training-sync", json=data, headers=game).status_code == 201
    assert client.post("/api/v1/me/sessions/" + data["session_id"] + "/evaluation", headers=game).status_code == 201
    assert client.get("/api/v1/me/sessions", headers=parent).json()[0]["id"] == data["session_id"]
    assert client.post("/api/v1/auth/logout", headers=parent).status_code == 204
    assert client.post("/api/v1/me/training-sync", json=data, headers=game).status_code == 401


def test_n8n_notification_only_for_new_evaluation(client, account_config, evaluator, monkeypatch):
    from app.routers import account_training
    from app.services import notifications

    received = []
    def send(payload):
        received.append(payload)
    monkeypatch.setattr(account_config, "N8N_WEBHOOK_URL", "https://example.invalid/webhook/test")
    monkeypatch.setattr(account_config, "N8N_WEBHOOK_SECRET", "test-only-secret")
    monkeypatch.setattr(account_training, "notify_training", send)
    account, headers = register_and_login(client, "notify_test")
    data = sync_payload()
    data.update(participant_id=account["participant_id"], alias=account["username"])
    assert client.post("/api/v1/me/training-sync", json=data, headers=headers).status_code == 201
    endpoint = "/api/v1/me/sessions/" + data["session_id"] + "/evaluation"
    assert received == []
    response = client.post(endpoint, headers=headers)
    assert response.status_code == 201
    assert len(received) == 1
    assert received[0]["session_id"] == data["session_id"]
    assert received[0]["username"] == account["username"]
    assert received[0]["score"] == response.json()["score"]
    assert set(received[0]) == {"session_id", "username", "modality", "emergency_type", "status", "duration_seconds", "score"}
    assert client.get(endpoint, headers=headers).status_code == 200
    assert client.post(endpoint, headers=headers).status_code == 200
    assert len(received) == 1

    # Transport errors must not propagate to the evaluation request.
    def fail(*args, **kwargs):
        raise RuntimeError("simulated transport failure")
    monkeypatch.setattr(notifications.httpx, "Client", fail)
    notifications.notify_training(received[0])
