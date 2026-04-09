"""
Pydantic schemas for client-to-client packet relay via server.
"""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas.common import USERNAME_PATTERN


class ServerRelayRequest(BaseModel):
    """
    Client asks the server to relay an encrypted packet to another user.
    
    If the recipient online, server pushes the packet over their
    WebSocket connection immediately. If offline, server stores the
    packet in a queue till the recipient reconnects 

    Notes: 
    - If no reconnection up to a configured TTL, packet deleted.
    - The server never inspects or decrypts `payload` it is opaque ciphertext
    that only the recipient's client can read.
    """

    model_config = ConfigDict(extra="forbid")

    recipient: str = Field(min_length=3, max_length=20, pattern=USERNAME_PATTERN)
    payload: str = Field(max_length=65536)

    @field_validator("recipient")
    @classmethod
    def canonicalize_recipient(cls, value: str) -> str:
        return value.lower()


class ServerRelayResult(BaseModel):
    """
    Reports what the server did with the relayed packet:

    queued=False    ->  recipient was online, pushed in real time
    queued=True     ->  recipient was offline, stored for later
    HTTP 404        ->  recipient does not exist
    HTTP 507        ->  recipient's queue is full
    """

    queued: bool


class RecipientDeviceTrustRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient: str = Field(min_length=3, max_length=20, pattern=USERNAME_PATTERN)
    device_id: str = Field(min_length=1, max_length=36)

    @field_validator("recipient")
    @classmethod
    def canonicalize_recipient(cls, value: str) -> str:
        return value.lower()
