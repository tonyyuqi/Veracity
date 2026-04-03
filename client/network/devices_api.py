from __future__ import annotations

import base64
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib import error, request

from network.base_api import BaseAPI
from network.helpers.http_error_parser import HttpErrorParser

_UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


@dataclass(frozen=True)
class RegisterBundleResult:
    is_success: bool
    message: str
    device_id: str | None = None


@dataclass(frozen=True)
class ReplaceKeyResult:
    is_success: bool
    message: str


@dataclass(frozen=True)
class UploadPreKeysResult:
    is_success: bool
    message: str
    uploaded: int | None = None


@dataclass(frozen=True)
class ClaimedPreKeyBundle:
    """
    Decoded prekey bundle claimed from the server.
    NOTE: All keys here are raw bytes and belong to the target peer (i.e. the other side you are trying to start X3DH with).
    """
    username: str                    # peer username
    device_id: str                   # peer device id
    identity_signing_key: bytes      # peer 32-byte Ed25519 identity signing public key
    identity_dh_key: bytes           # peer 32-byte X25519 identity DH public key
    signed_prekey_id: str            # peer signed-prekey id
    signed_prekey_pub: bytes         # peer 32-byte X25519 signed-prekey public key
    signed_prekey_expires_at: str    # peer signed-prekey expiry (UTC string)
    bundle_signature: bytes          # peer 64-byte Ed25519 signature over bundle fields
    one_time_prekey_id: str | None = None      # peer claimed one-time-prekey id (if any)
    one_time_prekey_pub: bytes | None = None   # peer claimed 32-byte X25519 OPK public key


@dataclass(frozen=True)
class ClaimBundleResult:
    is_success: bool
    message: str
    bundle: ClaimedPreKeyBundle | None = None


class DevicesAPI(BaseAPI):

    def register_prekey_bundle(
        self,
        access_token: str,
        identity_signing_pub: bytes,
        identity_dh_pub: bytes,
        signed_prekey_id: str,
        signed_prekey_pub: bytes,
        signed_prekey_expires_at: datetime,
        bundle_signature: bytes,
        one_time_prekeys: Sequence[tuple[str, bytes]],
    ) -> RegisterBundleResult:
        _R = RegisterBundleResult

        body = json.dumps({
            "identity_signing_key": _b64(identity_signing_pub),
            "identity_dh_key": _b64(identity_dh_pub),
            "signed_prekey": {
                "id": signed_prekey_id,
                "public_key": _b64(signed_prekey_pub),
                "expires_at": _format_utc(signed_prekey_expires_at),
            },
            "bundle_signature": _b64(bundle_signature),
            "one_time_prekeys": [
                {"id": pid, "public_key": _b64(pub)} for pid, pub in one_time_prekeys
            ],
        }).encode("utf-8")

        req = request.Request(
            url=f"{self._base_url}/devices/prekey-bundles",
            data=body, headers=self._auth_headers(access_token), method="POST",
        )

        try:
            with request.urlopen(req, timeout=self._timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw) if raw else {}
                if not isinstance(data, dict):
                    return _R(False, "Unexpected registration response.")
                device_id = data.get("device_id")
                assert device_id, f"Server success without device_id: {data!r}"
                return _R(True, "Device registered.", device_id)
        except error.HTTPError as e:
            return _R(False, self._parse_error(e))
        except (error.URLError, TimeoutError): return _R(False, "Cannot connect to server.")
        except json.JSONDecodeError: return _R(False, "Server returned malformed response.")


    def replace_signed_prekey(
        self,
        access_token: str,
        signed_prekey_id: str,
        signed_prekey_pub: bytes,
        signed_prekey_expires_at: datetime,
        bundle_signature: bytes,
    ) -> ReplaceKeyResult:
        _R = ReplaceKeyResult

        body = json.dumps({
            "signed_prekey": {
                "id": signed_prekey_id,
                "public_key": _b64(signed_prekey_pub),
                "expires_at": _format_utc(signed_prekey_expires_at),
            },
            "bundle_signature": _b64(bundle_signature),
        }).encode("utf-8")

        req = request.Request(
            url=f"{self._base_url}/devices/prekey-bundles/signed-prekey",
            data=body, headers=self._auth_headers(access_token), method="PUT",
        )

        try:
            request.urlopen(req, timeout=self._timeout_seconds)
            return _R(True, "Signed prekey rotated.")
        except error.HTTPError as e: return _R(False, self._parse_error(e))
        except (error.URLError, TimeoutError): return _R(False, "Cannot connect to server.")

    def upload_one_time_prekeys(
        self,
        access_token: str,
        one_time_prekeys: Sequence[tuple[str, bytes]],
    ) -> UploadPreKeysResult:
        _R = UploadPreKeysResult
        body = json.dumps({
            "one_time_prekeys": [
                {"id": pid, "public_key": _b64(pub)} for pid, pub in one_time_prekeys
            ],
        }).encode("utf-8")
        req = request.Request(
            url=f"{self._base_url}/devices/prekey-bundles/one-time-prekeys",
            data=body, headers=self._auth_headers(access_token), method="POST",
        )
        try:
            with request.urlopen(req, timeout=self._timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw) if raw else {}
                uploaded = data.get("uploaded") if isinstance(data, dict) else None
                return _R(True, "One-time prekeys uploaded.", uploaded)
        except error.HTTPError as e:
            return _R(False, self._parse_error(e))
        except (error.URLError, TimeoutError): return _R(False, "Cannot connect to server.")
        except json.JSONDecodeError: return _R(False, "Server returned malformed response.")


    def claim_prekey_bundle(
        self,
        access_token: str,
        target_username: str,
    ) -> ClaimBundleResult:
        req = request.Request(
            url=f"{self._base_url}/users/{target_username}/prekey-bundle",
            headers=self._auth_headers(access_token),
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=self._timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw) if raw else {}
                if not isinstance(data, dict):
                    return ClaimBundleResult(False, "Unexpected claim response.")
                spk = data.get("signed_prekey", {})
                opk = data.get("one_time_prekey")
                bundle = ClaimedPreKeyBundle(
                    username=data["username"],
                    device_id=data["device_id"],
                    identity_signing_key=_from_b64(data["identity_signing_key"]),
                    identity_dh_key=_from_b64(data["identity_dh_key"]),
                    signed_prekey_id=spk["id"],
                    signed_prekey_pub=_from_b64(spk["public_key"]),
                    signed_prekey_expires_at=spk["expires_at"],
                    bundle_signature=_from_b64(data["bundle_signature"]),
                    one_time_prekey_id=opk["id"] if opk else None,
                    one_time_prekey_pub=_from_b64(opk["public_key"]) if opk else None,
                )
                return ClaimBundleResult(True, "Bundle claimed.", bundle)
        except error.HTTPError as e:
            return ClaimBundleResult(False, self._parse_error(e))
        except (error.URLError, TimeoutError):
            return ClaimBundleResult(False, "Cannot connect to server.")
        except json.JSONDecodeError:
            return ClaimBundleResult(False, "Server returned malformed response.")

    def _auth_headers(self, token: str) -> dict[str, str]:
        return {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}

    def _parse_error(self, e: error.HTTPError) -> str:
        detail = HttpErrorParser.extract_detail(e.read().decode("utf-8"))
        match e.code:
            case 401:           return "Unauthorized. Please log in again."
            case 409:           return detail or "Resource conflict."
            case 422:           return detail or "Invalid request data."
            case c if c >= 500: return f"Server error ({c}). Try again later."
            case c:             return detail or f"Request failed ({c})."


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _from_b64(s: str) -> bytes:
    return base64.b64decode(s)


def _format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return dt.astimezone(timezone.utc).replace(microsecond=0).strftime(_UTC_FORMAT)
