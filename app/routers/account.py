from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.account_auth import authenticate, create_account, current_account, current_session, issue_game_token, issue_token, require_config, reserve
from app.core.config import settings
from app.core.database import get_db
from app.models.account import Account, AccountSession
from app.schemas.account import AccountResponse, Credentials, TokenResponse, GameTokenResponse

router = APIRouter(prefix="/api/v1/auth", tags=["Accounts"])


@router.post("/register", response_model=AccountResponse, status_code=201)
def register(data: Credentials, db: Session = Depends(get_db)):
    require_config()
    if not settings.AUTH_PUBLIC_REGISTRATION:
        raise HTTPException(403, "Registro publico desactivado")
    reserve(db, "register:global", 60, 10)
    return create_account(db, data.username, data.password.get_secret_value())


@router.post("/login", response_model=TokenResponse)
def login(data: Credentials, response: Response, db: Session = Depends(get_db)):
    require_config()
    account = authenticate(db, data.username, data.password.get_secret_value())
    token = issue_token(db, account)
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=token, expires_in=settings.AUTH_ACCESS_MINUTES * 60,
                         account=AccountResponse.model_validate(account))


@router.get("/me", response_model=AccountResponse)
def me(account: Account = Depends(current_account)):
    return account


@router.post("/logout", status_code=204)
def logout(auth: tuple[Account, AccountSession] = Depends(current_session), db: Session = Depends(get_db)):
    db.delete(auth[1])
    db.commit()
    return Response(status_code=204)


@router.post("/game-token", response_model=GameTokenResponse)
def game_token(response: Response, auth: tuple[Account, AccountSession] = Depends(current_session),
               db: Session = Depends(get_db)):
    account, parent = auth
    reserve(db, "game-token:" + str(account.id), 60, 10)
    token, remaining = issue_game_token(account, parent)
    response.headers["Cache-Control"] = "no-store"
    return GameTokenResponse(access_token=token, expires_in=remaining,
                             participant_id=account.participant_id, username=account.username)
