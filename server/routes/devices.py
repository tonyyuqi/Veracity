from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from routes.security import require_authenticated_session
from schemas.common import USERNAME_PATTERN
from schemas.devices import (
    DeviceRegistrationRequest,
    DeviceRegistrationResponse,
    KeyBundleResponse,
    OneTimePrekeyUploadRequest,
    OneTimePrekeyUploadResponse,
    SignedPreKeyRotationRequest,
)
from services.auth.sessions import AuthenticatedSession
from services.devices import (
    claim_key_bundle,
    register_device,
    rotate_signed_prekey,
    upload_onetime_prekeys,
)

router = APIRouter(tags=["devices"])


@router.post("/devices", response_model=DeviceRegistrationResponse, status_code=201)
def create_device(
    req: DeviceRegistrationRequest,
    authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
    """
    POST /devices HTTP/1.1
    Authorization: Bearer <access_token>
    Content-Type: application/json

    {
      "ik_pub": "<base64 32-byte X25519 identity public key>",
      "spk_pub": "<base64 32-byte X25519 signed prekey public key>",
      "spk_sig": "<base64 64-byte signature of spk_pub>",
      "opk_pubs": [
        "<base64 32-byte X25519 one-time prekey public key; must be unique>"
      ]
    }

    201
    {
      "device_id": "<device_id>"
    }

    401 {"detail": "Unauthorized"}
    422 {"detail": [...]} (validation error: missing/invalid fields)
    """
    return register_device(authenticated_session.user_id, req)


@router.put("/devices/signed-prekey", status_code=204, response_class=Response)
def update_signed_prekey(
    req: SignedPreKeyRotationRequest,
    authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
    """
    PUT /devices/signed-prekey HTTP/1.1
    Authorization: Bearer <access_token>
    Content-Type: application/json

    {
      "spk_pub": "<base64 32-byte X25519 signed prekey public key>",
      "spk_sig": "<base64 64-byte signature of spk_pub>"
    }

    204

    401 {"detail": "Unauthorized"}
    409 {"detail": "Active device required"}
    422 {"detail": [...]} (validation error: missing/invalid fields)
    """
    rotate_signed_prekey(authenticated_session.user_id, req)
    return Response(status_code=204)


@router.post(
    "/devices/onetime-prekeys",
    response_model=OneTimePrekeyUploadResponse,
    status_code=201,
)
def create_onetime_prekeys(
    req: OneTimePrekeyUploadRequest,
    authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
    """
    POST /devices/onetime-prekeys HTTP/1.1
    Authorization: Bearer <access_token>
    Content-Type: application/json

    {
      "opk_pubs": [
        "<base64 32-byte X25519 one-time prekey public key; each entry must be unique>"
      ]
    }

    201
    {
      "uploaded": "<number of prekeys stored>"
    }

    401 {"detail": "Unauthorized"}
    409 {"detail": "Active device required"}
    422 {"detail": [...]} (validation error: missing/invalid fields)
    """
    return upload_onetime_prekeys(authenticated_session.user_id, req)


@router.post("/users/{username}/key-bundle", response_model=KeyBundleResponse)
def create_key_bundle_claim(
    username: Annotated[str, Path(min_length=3, max_length=20, pattern=USERNAME_PATTERN)],
    _authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
    """
    POST /users/<username>/key-bundle HTTP/1.1
    Authorization: Bearer <access_token>

    200
    {
      "device_id": "<device_id>",
      "ik_pub": "<base64 32-byte X25519 identity public key>",
      "spk_id": "<signed prekey id>",
      "spk_pub": "<base64 32-byte X25519 signed prekey public key>",
      "spk_sig": "<base64 64-byte signature of spk_pub>",
      "opk_id": "<one-time prekey id or null>",
      "opk_pub": "<base64 32-byte X25519 one-time prekey public key or null>"
    }

    401 {"detail": "Unauthorized"}
    404 {"detail": "Key bundle not found"}
    422 {"detail": [...]} (validation error: invalid username/path format)
    """
    return claim_key_bundle(username)
