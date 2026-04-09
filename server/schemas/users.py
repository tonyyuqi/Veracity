"""
Pydantic schemas for user existence APIs.
"""

from pydantic import BaseModel, ConfigDict, Field

from schemas.common import USERNAME_PATTERN


class UserExistenceQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(
        min_length=3,
        max_length=20,
        pattern=USERNAME_PATTERN,
        description="Username must be lowercase alphanumeric or underscore, length: [3, 20]",
    )


class UserExistenceResponse(BaseModel):
    username: str
    exists: bool
