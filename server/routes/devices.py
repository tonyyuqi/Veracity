from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from routes.dependencies import require_authenticated_session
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
    return register_device(authenticated_session.user_id, req)


@router.put("/devices/signed-prekey", status_code=204, response_class=Response)
def update_signed_prekey(
    req: SignedPreKeyRotationRequest,
    authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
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
    return upload_onetime_prekeys(authenticated_session.user_id, req)


@router.post("/users/{username}/key-bundle", response_model=KeyBundleResponse)
def create_key_bundle_claim(
    username: Annotated[str, Path(min_length=3, max_length=20, pattern=USERNAME_PATTERN)],
    _authenticated_session: Annotated[AuthenticatedSession, Depends(require_authenticated_session)],
):
    return claim_key_bundle(username)
