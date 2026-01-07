"""Repository for working with case completion statistics."""

from __future__ import annotations

import logging

from app.db import db

logger = logging.getLogger(__name__)

VALID_STATS = {"started", "completed", "out_of_moves", "auto_finished"}


async def increment_case_stat(user_id: int, case_id: str, stat: str) -> None:
    """Increment statistics counter for user and case.
    
    Args:
        user_id: Telegram user ID.
        case_id: Case identifier (e.g., "fb_employee").
        stat: Statistic type from VALID_STATS.
        
    Raises:
        ValueError: If stat is not in allowed list.
    """
    if stat not in VALID_STATS:
        raise ValueError(f"Unknown stat: {stat}")
    
    if not db.is_connected:
        return
    
    try:
        await db.execute(
            """
            INSERT INTO case_stats (user_id, case_id, stat, cnt)
            VALUES ($1, $2, $3, 1)
            ON CONFLICT (user_id, case_id, stat)
            DO UPDATE SET cnt = case_stats.cnt + 1, updated_at = now()
            """,
            user_id,
            case_id,
            stat,
        )
    except Exception as e:
        logger.error(f"Error incrementing stat {stat} for {user_id}/{case_id}: {e}")


async def has_any_completed(user_id: int) -> bool:
    """Check if user has completed at least one case.
    
    Args:
        user_id: Telegram user ID.
        
    Returns:
        True if there is at least one completion.
    """
    if not db.is_connected:
        return False
    
    try:
        row = await db.fetchrow(
            """
            SELECT 1 FROM case_stats
            WHERE user_id = $1 AND stat = 'completed' AND cnt > 0
            LIMIT 1
            """,
            user_id,
        )
        return row is not None
    except Exception as e:
        logger.error(f"Error checking completions for {user_id}: {e}")
        return False
