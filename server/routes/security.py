"""
Security dependencies for protected routes.

This module turns the `Authorization` header into an
`AuthenticatedSession` that downstream route handlers can trust.

How it works:
- `require_bearer_token()` extracts `Bearer <token>` from the
  `Authorization` header.
- `require_authenticated_session()` validates that token and returns an
  `AuthenticatedSession`.
"""

from typing import Annotated

from fastapi import Depends, Header, HTTPException

from services.auth.sessions import (
    AuthenticatedDeviceSession,
    AuthenticatedSession,
    check_session_token,
    require_device_session,
)


def require_bearer_token(
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> str:
    if authorization is None:
        raise HTTPException(status_code=401, detail="Unauthorized")

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="Unauthorized")

    return parts[1]


def require_authenticated_session(
    token: Annotated[str, Depends(require_bearer_token)],
) -> AuthenticatedSession:
    """
    "Are you logged in?"
    verifies the bearer token is valid.

    Returns user identity. device_id is None if no device is bound yet.
    Use this for auth-only routes: login, session read, device registration.
    """
    return check_session_token(token)


def require_authenticated_device_session(
    authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
) -> AuthenticatedDeviceSession:
    """
    "Are you logged in AND on a registered device?"

    calls require_authenticated_session first,
    then checks that the session is bound to an active device.
    Returns 
    - 409 if logged in but no device bound; 
    - 401 if device was deactivated.
    Use this for device-key routes: SPK rotation, OPK upload, bundle claim.
    """
    return require_device_session(authenticated_session)
