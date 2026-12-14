"""User preference request and response schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserPreferencesUpdate(BaseModel):
    """Payload to create or update the authenticated user's preferences."""

    preferred_locations: list[str] = Field(default_factory=list)
    preferred_currency: str | None = Field(default=None, max_length=10)
    preferred_seniority: str | None = Field(default=None, max_length=50)
    preferred_work_mode: str | None = Field(default=None, max_length=50)
    preferred_job_titles: list[str] = Field(default_factory=list)
    skill_alias_preferences: dict[str, Any] = Field(default_factory=dict)
    other_preferences: dict[str, Any] = Field(default_factory=dict)


class UserPreferencesResponse(UserPreferencesUpdate):
    """Stored user preferences returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    created_at: datetime
    updated_at: datetime
