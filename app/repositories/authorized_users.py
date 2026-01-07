"""Repository for working with authorized users."""

from __future__ import annotations

import logging
from typing import Optional, Dict, Any

from app.db import db

logger = logging.getLogger(__name__)


async def get_role_by_user_id(user_id: int) -> Optional[str]:
    """Get user role by their ID.
    
    Args:
        user_id: Telegram user ID.
        
    Returns:
        Role ("user", "admin") or None if not found.
    """
    if not db.is_connected:
        return None
    try:
        return await db.fetchval(
            "SELECT role FROM authorized_users WHERE user_id = $1",
            user_id,
        )
    except Exception as e:
        logger.error(f"Error getting role for user {user_id}: {e}")
        return None


async def upsert_authorized_user(user_id: int, role: str) -> None:
    """Create or update an authorized user.
    
    Args:
        user_id: Telegram user ID.
        role: User role ("user" or "admin").
    """
    if not db.is_connected:
        return
    try:
        await db.execute(
            """
            INSERT INTO authorized_users (user_id, role)
            VALUES ($1, $2)
            ON CONFLICT (user_id) DO UPDATE SET role = excluded.role
            """,
            user_id,
            role,
        )
    except Exception as e:
        logger.error(f"Error upserting user {user_id}: {e}")
        raise


async def get_authorized_user(user_id: int) -> Optional[Dict[str, Any]]:
    """Get full information about an authorized user.
    
    Args:
        user_id: Telegram user ID.
        
    Returns:
        Dictionary with user_id, role, created_at or None.
    """
    if not db.is_connected:
        return None
    try:
        row = await db.fetchrow(
            "SELECT user_id, role, created_at FROM authorized_users WHERE user_id = $1",
            user_id,
        )
        if row is None:
            return None
        return {
            "user_id": row["user_id"],
            "role": row["role"],
            "created_at": row["created_at"],
        }
    except Exception as e:
        logger.error(f"Error getting user {user_id}: {e}")
        return None
