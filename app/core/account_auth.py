import hashlib
import re
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.account import Account, AccountSession, AuthRateLimit
from app.models.participant import Participant

# Bounded memory cost, independent random salts. No plaintext storage.
hasher = PasswordHasher(time_cost=3, memory_cost=19456, parallelism=1)
dummy_hash = hasher.hash("dummy-credential-not-used-for-login")
bearer = HTTPBearer(auto_error=False, scheme_name="AccountBearer")
ISSUER = "cebe-backend"
AUDIENCE = "cebe-account"
GAME_AUDIENCE = "cebe-training"


def require_config():
    secret = settings.AUTH_JWT_SECRET
    if len(secret.encode()) < 32 or secret in (settings.TRAINING_API_KEY, settings.EVALUATION_API_KEY):
        raise HTTPException(503, "Autenticacion de cuentas no configurada")
    return secret


def normalize_username(value: str) -> str:
    name = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9_][a-z0-9_.-]{2,39}", name):
        raise HTTPException(422, "Usuario: 3 a 40 caracteres alfanumericos, punto, guion o guion bajo")
    return name


def validate_password(password: str):
    if not 12 <= len(password) <= 128 or len(password.encode("utf-8")) > 512:
        raise HTTPException(422, "La contrasena debe tener entre 12 y 128 caracteres")


def reserve(db: Session, bucket: str, seconds: int, limit: int):
    window = int(datetime.now(timezone.utc).timestamp()) // seconds
    insert = {"postgresql": pg_insert, "sqlite": sqlite_insert}[db.get_bind().dialect.name]
    row = insert(AuthRateLimit).values(bucket=bucket, window=window, requests=1)
    row = row.on_conflict_do_update(
        index_elements=[AuthRateLimit.bucket],
        set_={"window": window, "requests": case((AuthRateLimit.window == window, AuthRateLimit.requests + 1), else_=1)},
        where=or_(AuthRateLimit.window < window, (AuthRateLimit.window == window) & (AuthRateLimit.requests < limit)),
    ).returning(AuthRateLimit.requests)
    allowed = db.scalar(row) is not None
    db.commit()
    if not allowed:
        raise HTTPException(429, "Demasiadas solicitudes; intente mas tarde", headers={"Retry-After": str(seconds)})


def login_budget(db: Session, name: str):
    reserve(db, "login:global", 60, 60)
    digest = hashlib.sha256(name.encode()).hexdigest()
    reserve(db, "login:user:" + digest, 300, 8)


def create_account(db: Session, username: str, password: str, role: str = "participant") -> Account:
    name = normalize_username(username)
    validate_password(password)
    if role not in ("participant", "admin"):
        raise ValueError("Invalid role")
    participant = Participant(alias=name)
    try:
        db.add(participant)
        db.flush()
        account = Account(username=name, participant_id=participant.id, password_hash=hasher.hash(password), role=role)
        db.add(account)
        db.commit()
        db.refresh(account)
        return account
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Nombre de usuario no disponible") from None


def authenticate(db: Session, username: str, password: str) -> Account:
    name = normalize_username(username)
    login_budget(db, name)
    if len(password) > 128 or len(password.encode("utf-8")) > 512:
        raise HTTPException(401, "Usuario o contrasena incorrectos")
    account = db.scalar(select(Account).where(Account.username == name))
    try:
        verified = hasher.verify(account.password_hash if account else dummy_hash, password)
    except VerificationError:
        verified = False
    if not verified or account is None or not account.active:
        raise HTTPException(401, "Usuario o contrasena incorrectos")
    if hasher.check_needs_rehash(account.password_hash):
        account.password_hash = hasher.hash(password)
        db.commit()
    return account


def issue_token(db: Session, account: Account):
    secret = require_config()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=settings.AUTH_ACCESS_MINUTES)
    token_id = uuid4()
    db.execute(delete(AccountSession).where(AccountSession.expires_at <= now))
    db.add(AccountSession(id=token_id, account_id=account.id, expires_at=expires))
    db.commit()
    token = jwt.encode(
        {"sub": str(account.id), "jti": str(token_id), "iat": now, "exp": expires, "iss": ISSUER, "aud": AUDIENCE},
        secret, algorithm="HS256",
    )
    return token


def _validated_session(credentials, db, audience):
    secret = require_config()
    unauthorized = HTTPException(401, "Sesion invalida o expirada", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise unauthorized
    try:
        claims = jwt.decode(credentials.credentials, secret, algorithms=["HS256"], issuer=ISSUER, audience=audience,
                            options={"require": ["sub", "jti", "iat", "exp", "iss", "aud"]})
        if claims["aud"] != audience:
            raise ValueError("Unexpected audience")
        account_id, token_id = UUID(claims["sub"]), UUID(claims["jti"])
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
        raise unauthorized from None
    account = db.get(Account, account_id)
    session = db.get(AccountSession, token_id)
    if account is None or not account.active or session is None or session.account_id != account.id:
        raise unauthorized
    expires = session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc):
        raise unauthorized
    return account, session


def current_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> tuple[Account, AccountSession]:
    return _validated_session(credentials, db, AUDIENCE)


def issue_game_token(account: Account, session: AccountSession) -> tuple[str, int]:
    # Share the revocable parent session, but use a distinct, strictly validated audience.
    now = datetime.now(timezone.utc)
    expires = session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    remaining = int((expires - now).total_seconds())
    if remaining < 60:
        raise HTTPException(401, "Inicia sesion nuevamente antes de jugar")
    token = jwt.encode(
        {"sub": str(account.id), "jti": str(session.id), "iat": now,
         "exp": expires, "iss": ISSUER, "aud": GAME_AUDIENCE},
        require_config(), algorithm="HS256",
    )
    return token, remaining


def current_training_account(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Account:
    # Existing authenticated account clients remain compatible.
    try:
        return _validated_session(credentials, db, GAME_AUDIENCE)[0]
    except HTTPException as exc:
        if exc.status_code != 401:
            raise
    return _validated_session(credentials, db, AUDIENCE)[0]


def current_account(auth: tuple[Account, AccountSession] = Depends(current_session)) -> Account:
    return auth[0]


def require_admin(account: Account = Depends(current_account)) -> Account:
    if account.role != "admin":
        raise HTTPException(403, "Se requiere rol de administrador")
    return account
