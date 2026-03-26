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
        payload = json.dumps({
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

        reg_request = request.Request(
            url=f"{self._base_url}/devices/prekey-bundles",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {access_token}",
            },
            method="POST",
        )

        _Result = RegisterBundleResult
        try:
            with request.urlopen(reg_request, timeout=self._timeout_seconds) as response:
                raw_body = response.read().decode("utf-8")
                data = json.loads(raw_body) if raw_body else {}
                if not isinstance(data, dict):
                    return _Result(False, "Unexpected registration response.")
                device_id = data.get("device_id")
                assert device_id, f"Server success without device_id: {data!r}"
                return _Result(True, "Device registered.", device_id)
        except error.HTTPError as http_error:
            detail = HttpErrorParser.extract_detail(http_error.read().decode("utf-8"))
            match http_error.code:
                case 401:           return _Result(False, "Unauthorized. Please log in again.")
                case 409:           return _Result(False, detail or "Registration conflict.")
                case 422:           return _Result(False, detail or "Invalid prekey bundle.")
                case c if c >= 500: return _Result(False, f"Server error ({c}). Try again later.")
                case c:             return _Result(False, detail or f"Request failed ({c}).")
        except (error.URLError, TimeoutError):
            return _Result(False, "Cannot connect to server.")
        except json.JSONDecodeError:
            return _Result(False, "Server returned malformed response.")


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return dt.astimezone(timezone.utc).replace(microsecond=0).strftime(_UTC_FORMAT)
