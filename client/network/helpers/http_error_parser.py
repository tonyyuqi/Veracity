import json
from typing import Any


class HttpErrorParser:
    @staticmethod
    def _decode_json(response_body: str) -> dict[str, Any] | None:
        if not response_body:
            return None
        try:
            data = json.loads(response_body)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def extract_detail(response_body: str) -> str:
        data = HttpErrorParser._decode_json(response_body)
        if data is None:
            return ""
        detail = data.get("detail")
        if isinstance(detail, str):
            return detail
        if not isinstance(detail, list) or not detail:
            return ""
        messages: list[str] = []
        for item in detail:
            if not isinstance(item, dict):
                continue
            message = item.get("msg")
            location = item.get("loc")
            if not isinstance(message, str):
                continue
            if isinstance(location, list) and location:
                location_text = ".".join(str(part) for part in location)
                messages.append(f"{location_text}: {message}")
            else:
                messages.append(message)
        return ";\n\n".join(messages)
