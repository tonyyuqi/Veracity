from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request

from schemas import LoginRequest, LoginResponse, RegisterRequest, RegisterResponse, TokenResponse
from services.auth import login_user, register_user
from services.auth.sessions import check_session_token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(req: RegisterRequest):
    return register_user(req)


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, request: Request):
    client_ip = request.client.host if request.client else None
    return login_user(req, client_ip)


@router.get("/token", response_model=TokenResponse)
def token(
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
):
    if authorization is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    scheme, _, bearer_token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not bearer_token:
        raise HTTPException(status_code=401, detail="Unauthorized")

    authenticated_user = check_session_token(bearer_token)
    return TokenResponse(
        user_id=authenticated_user.user_id,
        username=authenticated_user.username,
        session_id=authenticated_user.session_id,
    )
