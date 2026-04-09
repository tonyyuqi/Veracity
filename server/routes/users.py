from typing import Annotated

from fastapi import APIRouter, Depends

from routes.security import require_authenticated_session
from schemas.users import UserExistenceQuery, UserExistenceResponse
from services.auth.sessions import AuthenticatedSession
from services.users import user_exists

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/exists", response_model=UserExistenceResponse)
def read_user_existence(
    query: Annotated[UserExistenceQuery, Depends()],
    _authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
    """
    GET /users/exists?username=<username> HTTP/1.1
    Authorization: Bearer <access_token>

    200
    {
      "username": "<username>",
      "exists": true
    }

    This endpoint reports only whether the account exists. It does not imply
    that the user has an active device, an available prekey bundle, or can
    currently receive messages.

    401 {"detail": "Unauthorized"}
    422 {"detail": [...]} (validation error: invalid username format)
    """
    return UserExistenceResponse(
        username=query.username,
        exists=user_exists(query.username),
    )
