"""User-scoped preferences endpoints synced with PostgreSQL and LangGraph Store."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.persistence import (
    delete_user_preferences_from_store,
    save_user_preferences_to_store,
)
from app.api.dependencies import get_current_user
from app.database.models import User, UserPreference
from app.database.session import get_db
from app.schemas.preferences import UserPreferencesResponse, UserPreferencesUpdate

router = APIRouter(prefix="/preferences", tags=["Preferences"])


def _get_or_create_preferences(db: Session, user: User) -> UserPreference:
    """Fetch existing preferences for the user or create a default row."""
    preferences = db.scalar(
        select(UserPreference).where(UserPreference.user_id == user.id)
    )
    if preferences is None:
        preferences = UserPreference(user_id=user.id)
        db.add(preferences)
        db.commit()
        db.refresh(preferences)
    return preferences


def _sync_store(user: User, preferences: UserPreference) -> None:
    """Mirror user preferences into the LangGraph long-term Store."""
    save_user_preferences_to_store(
        user_id=str(user.id),
        preferences={
            "preferred_locations": preferences.preferred_locations,
            "preferred_currency": preferences.preferred_currency,
            "preferred_seniority": preferences.preferred_seniority,
            "preferred_work_mode": preferences.preferred_work_mode,
            "preferred_job_titles": preferences.preferred_job_titles,
            "skill_alias_preferences": preferences.skill_alias_preferences,
            "other_preferences": preferences.other_preferences,
        },
    )


@router.get("", response_model=UserPreferencesResponse)
def get_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPreferencesResponse:
    """Return the authenticated user's saved recruiting preferences."""
    preferences = _get_or_create_preferences(db, current_user)
    return UserPreferencesResponse.model_validate(preferences)


@router.post("", response_model=UserPreferencesResponse, status_code=status.HTTP_201_CREATED)
def create_or_replace_preferences(
    payload: UserPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPreferencesResponse:
    """Create or replace the authenticated user's saved recruiting preferences."""
    return update_preferences(payload=payload, current_user=current_user, db=db)


@router.put("", response_model=UserPreferencesResponse)
def update_preferences(
    payload: UserPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserPreferencesResponse:
    """Update the authenticated user's saved recruiting preferences."""
    preferences = _get_or_create_preferences(db, current_user)

    preferences.preferred_locations = payload.preferred_locations
    preferences.preferred_currency = payload.preferred_currency
    preferences.preferred_seniority = payload.preferred_seniority
    preferences.preferred_work_mode = payload.preferred_work_mode
    preferences.preferred_job_titles = payload.preferred_job_titles
    preferences.skill_alias_preferences = payload.skill_alias_preferences
    preferences.other_preferences = payload.other_preferences

    db.commit()
    db.refresh(preferences)
    _sync_store(current_user, preferences)
    return UserPreferencesResponse.model_validate(preferences)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete the authenticated user's saved recruiting preferences from DB and Store."""
    preferences = db.scalar(
        select(UserPreference).where(UserPreference.user_id == current_user.id)
    )
    if preferences is not None:
        db.delete(preferences)
        db.commit()
    delete_user_preferences_from_store(user_id=str(current_user.id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
