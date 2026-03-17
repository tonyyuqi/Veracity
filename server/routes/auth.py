from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response

from schemas import LoginRequest, LoginResponse, RegisterRequest, RegisterResponse, SessionResponse
from services.auth import login_user, register_user
from services.auth.sessions import check_session_token, revoke_session_token

router = APIRouter(prefix="/auth", tags=["auth"])


def _require_bearer_token(
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> str:
    if authorization is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="Unauthorized")

    return parts[1]


@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(req: RegisterRequest):
    return register_user(req)


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, request: Request):
    client_ip = request.client.host if request.client else None
    return login_user(req, client_ip)


@router.get("/session", response_model=SessionResponse)
def read_session(token: Annotated[str, Depends(_require_bearer_token)]):
    authenticated_session = check_session_token(token)
    return SessionResponse(
        user_id=authenticated_session.user_id,
        username=authenticated_session.username,
        session_id=authenticated_session.session_id,
    )


@router.delete("/session", status_code=204, response_class=Response)
def delete_session(token: Annotated[str, Depends(_require_bearer_token)]):
    revoke_session_token(token)
    return Response(status_code=204)
