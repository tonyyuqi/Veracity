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

from services.auth.sessions import AuthenticatedSession, check_session_token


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
    return check_session_token(token)
