"""Who may use the site."""

from app.config import Settings
from app.models import User

BLOCKED = "This account has been blocked."
NOT_INVITED = "This Google account isn’t on the invite list yet."


def is_invited(email: str, settings: Settings) -> bool:
    return email.lower() in settings.invited_emails


def access_refusal(email: str, user: User | None, settings: Settings) -> str | None:
    """Why this person can't use the site, or None if they can. `user` is None on first sign-in."""
    if user is not None and user.banned_at is not None:
        return BLOCKED
    if settings.open_signup or is_invited(email, settings):
        return None
    return NOT_INVITED
