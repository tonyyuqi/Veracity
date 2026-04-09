"""
Pydantic schemas for client-to-client packet relay via server.
"""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas.common import USERNAME_PATTERN


class SendPacketViaServerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient: str = Field(min_length=3, max_length=20, pattern=USERNAME_PATTERN)
    payload: str = Field(max_length=65536)

    @field_validator("recipient")
    @classmethod
    def canonicalize_recipient(cls, value: str) -> str:
        return value.lower()


class SendPacketViaServerResponse(BaseModel):
    delivered: bool
    queued: bool
