from enum import StrEnum


class PendingPeerRelationshipState(StrEnum):
    SENT = "sent"
    RECEIVED = "received"
