from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from routes.dependencies import require_authenticated_session, require_bearer_token
from schemas.auth import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    RegisterResponse,
    SessionResponse,
)
from services.auth import login_user, register_user
from services.auth.sessions import AuthenticatedSession, revoke_session_token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(req: RegisterRequest, request: Request):
    client_ip = request.client.host if request.client else None
    return register_user(req, client_ip)


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, request: Request):
    client_ip = request.client.host if request.client else None
    return login_user(req, client_ip)


@router.get("/session", response_model=SessionResponse)
def read_session(
    authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
    return SessionResponse(
        user_id=authenticated_session.user_id,
        username=authenticated_session.username,
        session_id=authenticated_session.session_id,
    )


@router.delete("/session", status_code=204, response_class=Response)
def delete_session(token: Annotated[str, Depends(require_bearer_token)]):
    revoke_session_token(token)
    return Response(status_code=204)
