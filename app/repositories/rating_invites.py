"""Repository for managing survey invitation locks.

Ensures that a user receives an invitation only once.
"""

from __future__ import annotations

import logging

from app.db import db

logger = logging.getLogger(__name__)


async def acquire_rating_invite_lock(user_id: int) -> bool:
    """Attempt to acquire invitation lock for user.
    
    Uses unique primary key for atomicity:
    if record already exists, INSERT will fail.
    
    Args:
        user_id: Telegram user ID.
        
    Returns:
        True if this is the first invitation (record created),
        False if user has already been invited.
    """
    if not db.is_connected:
        return False
    
    try:
        await db.execute(
            """
            INSERT INTO rating_invites (user_id) VALUES ($1)
            """,
            user_id,
        )
        return True
    except Exception:
        # UniqueViolation or other error — user already invited
        return False
