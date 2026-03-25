from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from routes.security import require_authenticated_device_session, require_authenticated_session
from schemas.common import USERNAME_PATTERN
from schemas.devices import (
    OneTimePreKeyUploadRequest,
    OneTimePreKeyUploadResponse,
    PrekeyBundleClaimResponse,
    PrekeyBundleRegistrationRequest,
    PrekeyBundleRegistrationResponse,
    SignedPreKeyReplacementRequest,
)
from services.auth.sessions import AuthenticatedDeviceSession, AuthenticatedSession
from services.devices import (
    claim_prekey_bundle as claim_prekey_bundle_service,
    register_prekey_bundle as register_prekey_bundle_service,
    replace_signed_prekey as replace_signed_prekey_service,
    upload_one_time_prekeys as upload_one_time_prekeys_service,
)

router = APIRouter(tags=["devices"])


@router.post("/devices/prekey-bundles", response_model=PrekeyBundleRegistrationResponse, status_code=201)
def register_prekey_bundle(
    req: PrekeyBundleRegistrationRequest,
    authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
    """
    Register a new device with a complete prekey bundle.

    This endpoint creates the device, stores all prekeys, AND automatically
    binds the current session to the new device — all in one atomic transaction.
    The client does NOT need to call PUT /auth/session/device afterwards.

    PUT /auth/session/device is only needed when re-logging in with an
    existing device (new session, same device).

    POST /devices/prekey-bundles HTTP/1.1
    Authorization: Bearer <access_token>
    Content-Type: application/json

    {
      "identity_signing_key": "<base64 32-byte Ed25519 public key>",
      "identity_dh_key": "<base64 32-byte X25519 public key>",
      "signed_prekey": {
        "id": "<client-generated canonical UUID>",
        "public_key": "<base64 32-byte X25519 public key>",
        "expires_at": "<UTC timestamp in YYYY-MM-DDTHH:MM:SSZ format>"
      },
      "bundle_signature": "<base64 64-byte Ed25519 signature>",
      "one_time_prekeys": [
        {
          "id": "<client-generated canonical UUID>",
          "public_key": "<base64 32-byte X25519 public key>"
        }
      ]
    }

    201
    {
      "device_id": "<device_id>"
    }

    401 {"detail": "Unauthorized"}
    409 {"detail": "Resource conflict"}
    422 {"detail": [...]} (validation error: missing/invalid fields)
    422 {"detail": "Invalid bundle signature"}
    422 {"detail": "Signed prekey must expire in the future"}
    """
    return register_prekey_bundle_service(
        user_id=authenticated_session.user_id,
        username=authenticated_session.username,
        session_id=authenticated_session.session_id,
        req=req,
    )


@router.put("/devices/prekey-bundles/signed-prekey", status_code=204, response_class=Response)
def replace_signed_prekey(
    req: SignedPreKeyReplacementRequest,
    authenticated_session: Annotated[AuthenticatedDeviceSession, Depends(require_authenticated_device_session)],
):
    """
    PUT /devices/prekey-bundles/signed-prekey HTTP/1.1
    Authorization: Bearer <access_token>
    Content-Type: application/json

    {
      "signed_prekey": {
        "id": "<client-generated canonical UUID>",
        "public_key": "<base64 32-byte X25519 public key>",
        "expires_at": "<UTC timestamp in YYYY-MM-DDTHH:MM:SSZ format>"
      },
      "bundle_signature": "<base64 64-byte Ed25519 signature>"
    }

    204

    401 {"detail": "Unauthorized"}
    409 {"detail": "Active device session required"}
    409 {"detail": "Resource conflict"}
    422 {"detail": [...]} (validation error: missing/invalid fields)
    422 {"detail": "Invalid bundle signature"}
    422 {"detail": "Signed prekey must expire in the future"}
    """
    replace_signed_prekey_service(
        user_id=authenticated_session.user_id,
        device_id=authenticated_session.device_id,
        username=authenticated_session.username,
        req=req,
    )
    return Response(status_code=204)


@router.post(
    "/devices/prekey-bundles/one-time-prekeys",
    response_model=OneTimePreKeyUploadResponse,
    status_code=201,
)
def upload_one_time_prekeys(
    req: OneTimePreKeyUploadRequest,
    authenticated_session: Annotated[AuthenticatedDeviceSession, Depends(require_authenticated_device_session)],
):
    """
    POST /devices/prekey-bundles/one-time-prekeys HTTP/1.1
    Authorization: Bearer <access_token>
    Content-Type: application/json

    {
      "one_time_prekeys": [
        {
          "id": "<client-generated canonical UUID>",
          "public_key": "<base64 32-byte X25519 public key>"
        }
      ]
    }

    201
    {
      "uploaded": "<number of one-time prekeys stored>"
    }

    401 {"detail": "Unauthorized"}
    409 {"detail": "Active device session required"}
    409 {"detail": "Resource conflict"}
    422 {"detail": [...]} (validation error: missing/invalid fields)
    """
    return upload_one_time_prekeys_service(
        authenticated_session.user_id,
        authenticated_session.device_id,
        req,
    )


@router.post("/users/{username}/prekey-bundle", response_model=PrekeyBundleClaimResponse)
def claim_prekey_bundle(
    username: Annotated[str, Path(min_length=3, max_length=20, pattern=USERNAME_PATTERN)],
    _authenticated_session: Annotated[AuthenticatedDeviceSession, Depends(require_authenticated_device_session)],
):
    """
    POST /users/<username>/prekey-bundle HTTP/1.1
    Authorization: Bearer <access_token>

    200
    {
      "device_id": "<device_id>",
      "identity_signing_key": "<base64 32-byte Ed25519 public key>",
      "identity_dh_key": "<base64 32-byte X25519 public key>",
      "signed_prekey": {
        "id": "<client-generated canonical UUID>",
        "public_key": "<base64 32-byte X25519 public key>",
        "expires_at": "<UTC timestamp in YYYY-MM-DDTHH:MM:SSZ format>"
      },
      "bundle_signature": "<base64 64-byte Ed25519 signature>",
      "one_time_prekey": {
        "id": "<client-generated canonical UUID>",
        "public_key": "<base64 32-byte X25519 public key>"
      }
    }

    401 {"detail": "Unauthorized"}
    409 {"detail": "Active device session required"}
    404 {"detail": "Key bundle not found"}
    422 {"detail": [...]} (validation error: invalid username/path format)
    """
    return claim_prekey_bundle_service(username)
