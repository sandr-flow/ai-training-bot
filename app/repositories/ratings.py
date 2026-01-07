"""Repository for working with user ratings and comments."""

from __future__ import annotations

import logging
from typing import Optional, Dict

from app.db import db

logger = logging.getLogger(__name__)

RATING_QUESTIONS = [
    "overall_impression",
    "recommend_to_colleagues",
    "will_help_at_work",
]


async def upsert_rating(user_id: int, question: str, rating: int) -> None:
    """Save or update user rating for a question.
    
    Args:
        user_id: Telegram user ID.
        question: Question key from RATING_QUESTIONS.
        rating: Rating value (1-5).
        
    Raises:
        ValueError: If question is not in allowed list.
    """
    if question not in RATING_QUESTIONS:
        raise ValueError(f"Unknown rating question: {question}")
    
    if not db.is_connected:
        return
    
    try:
        await db.execute(
            """
            INSERT INTO bot_ratings (user_id, question, rating)
            VALUES ($1, $2, $3)
            ON CONFLICT (user_id, question) DO UPDATE
            SET rating = excluded.rating, updated_at = now()
            """,
            user_id,
            question,
            rating,
        )
    except Exception as e:
        logger.error(f"Error saving rating for {user_id}: {e}")
        raise


async def get_user_ratings(user_id: int) -> Dict[str, int]:
    """Get all ratings for a user.
    
    Args:
        user_id: Telegram user ID.
        
    Returns:
        Dictionary {question: rating}.
    """
    if not db.is_connected:
        return {}
    
    try:
        rows = await db.fetch(
            """
            SELECT question, rating
            FROM bot_ratings
            WHERE user_id = $1
            """,
            user_id,
        )
        return {str(r["question"]): int(r["rating"]) for r in rows}
    except Exception as e:
        logger.error(f"Error getting ratings for {user_id}: {e}")
        return {}


async def get_user_rating_for_question(user_id: int, question: str) -> Optional[int]:
    """Get user rating for a specific question.
    
    Args:
        user_id: Telegram user ID.
        question: Question key.
        
    Returns:
        Rating value or None.
    """
    if not db.is_connected:
        return None
    
    try:
        row = await db.fetchrow(
            """
            SELECT rating
            FROM bot_ratings
            WHERE user_id = $1 AND question = $2
            """,
            user_id,
            question,
        )
        return int(row["rating"]) if row else None
    except Exception as e:
        logger.error(f"Error getting rating {question} for {user_id}: {e}")
        return None


async def insert_rating_comment(user_id: int, comment: str) -> None:
    """Add a new text comment. Does not overwrite existing ones.
    
    Args:
        user_id: Telegram user ID.
        comment: Comment text.
    """
    if not db.is_connected:
        return
    
    try:
        await db.execute(
            """
            INSERT INTO rating_comments (user_id, comment)
            VALUES ($1, $2)
            """,
            user_id,
            comment,
        )
    except Exception as e:
        logger.error(f"Error saving comment for {user_id}: {e}")
        raise
