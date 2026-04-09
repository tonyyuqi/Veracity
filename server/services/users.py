from database import get_session
from models import User


def user_exists(username: str) -> bool:
    """
    Return whether an account with the given canonical username exists.

    This deliberately answers only account existence. It does not inspect
    device registration, prekey availability, or message-delivery state.
    """
    with get_session() as session:
        return session.query(User.id).filter_by(username=username).first() is not None
