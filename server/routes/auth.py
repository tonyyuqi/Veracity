from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from routes.security import require_authenticated_session, require_bearer_token
from schemas.auth import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    RegisterResponse,
    SessionDeviceBindRequest,
    SessionResponse,
)
from services.auth import login_user, register_user
from services.auth.sessions import AuthenticatedSession, bind_session_to_device, revoke_session_token

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(req: RegisterRequest, request: Request):
    """
    POST /auth/register HTTP/1.1
    Content-Type: application/json

    {
      "username": "<alphanumeric username (3-20 chars)>",
      "password": "<8-128 char password w/ at least 1 letter, 1 digit, 1 symbol>"
    }

    201
    {
      "user_id": "<user_id>",
      "otp_uri": "<otpauth URI for TOTP setup>"
    }

    409 {"detail": "Username already taken"}
    422 {"detail": [...]} (validation error: missing/invalid fields)
    429 {"detail": "Too many attempts"}
    """
    client_ip = request.client.host if request.client else None
    return register_user(req, client_ip)


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, request: Request):
    """
    POST /auth/login HTTP/1.1
    Content-Type: application/json

    {
      "username": "<username>",
      "password": "<account password>",
      "otp": "<6-digit TOTP code>"
    }

    200
    {
      "access_token": "<bearer token>",
      "token_type": "bearer",
      "expires_at": "<ISO 8601 UTC timestamp>",
      "user_id": "<user_id>",
      "username": "<username>",
      "session_id": "<session_id>",
      "device_id": null
    }

    401 {"detail": "Invalid credentials"}
    422 {"detail": [...]} (validation error: missing/invalid fields)
    429 {"detail": "Too many login attempts"}
    """
    client_ip = request.client.host if request.client else None
    return login_user(req, client_ip)


@router.get("/session", response_model=SessionResponse)
def read_session(
    authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
    """
    GET /auth/session HTTP/1.1
    Authorization: Bearer <access_token>

    200
    {
      "user_id": "<user_id>",
      "username": "<username>",
      "session_id": "<session_id>",
      "device_id": "<device_id|null>"
    }

    401 {"detail": "Unauthorized"}
    """
    return SessionResponse(
        user_id=authenticated_session.user_id,
        username=authenticated_session.username,
        session_id=authenticated_session.session_id,
        device_id=authenticated_session.device_id,
    )


@router.put("/session/device", response_model=SessionResponse)
def bind_session_device(
    req: SessionDeviceBindRequest,
    authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
    """
    Re-bind an existing device to a new session (e.g. after re-login).

    This is NOT needed after initial device registration — POST /devices/prekey-bundles
    already binds the session automatically within its transaction. This endpoint
    is only for when a user logs in again (new session) and needs to re-attach
    their existing device.

    Requires an Ed25519 signature over "PV-SESSION-BIND\\0{session_id}\\0{username}\\0{device_id}"
    to prove the caller holds the device's identity signing private key.

    PUT /auth/session/device HTTP/1.1
    Authorization: Bearer <access_token>
    Content-Type: application/json

    {
      "device_id": "<active device_id>",
      "bind_signature": "<base64 64-byte Ed25519 signature>"
    }

    200
    {
      "user_id": "<user_id>",
      "username": "<username>",
      "session_id": "<session_id>",
      "device_id": "<device_id>"
    }

    401 {"detail": "Unauthorized"}
    404 {"detail": "Active device not found"}
    409 {"detail": "Active device session already established"}
    422 {"detail": "Invalid device bind signature"}
    """
    bound_session = bind_session_to_device(
        authenticated_session,
        req.device_id,
        req.bind_signature,
    )
    return SessionResponse(
        user_id=bound_session.user_id,
        username=bound_session.username,
        session_id=bound_session.session_id,
        device_id=bound_session.device_id,
    )


@router.delete("/session", status_code=204, response_class=Response)
def delete_session(token: Annotated[str, Depends(require_bearer_token)]):
    """
    DELETE /auth/session HTTP/1.1
    Authorization: Bearer <access_token>

    204

    401 {"detail": "Unauthorized"}
    """
    revoke_session_token(token)
    return Response(status_code=204)
