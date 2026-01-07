"""PostgreSQL dialogue history storage.

Uses centralized connection pool from app.db.
"""

import json
import logging
from typing import List

from app.db import db
from app.providers.base import AIMessage
from .base import ConversationStorage

logger = logging.getLogger(__name__)


class PostgresStorage(ConversationStorage):
    """PostgreSQL dialogue history storage.
    
    Uses global connection pool from app.db.Database.
    Requires prior db.connect() call at application start.
    """

    async def save_message(
        self, user_id: int, provider_type: str, message: AIMessage
    ) -> None:
        """Save message to database.

        Args:
            user_id: User ID.
            provider_type: Provider type (openai, gemini, etc.).
            message: Message to save.
        """
        if not db.is_connected:
            return

        try:
            metadata_json = json.dumps(message.metadata) if message.metadata else None

            await db.execute(
                """
                INSERT INTO conversations (user_id, provider_type, role, content, metadata, created_at)
                VALUES ($1, $2, $3, $4, $5, NOW())
                """,
                user_id,
                provider_type,
                message.role,
                message.content,
                metadata_json,
            )
            logger.debug(
                f"Saved message to DB: user={user_id}, provider={provider_type}, role={message.role}"
            )
        except Exception as e:
            logger.error(f"Error saving message to DB: {e}")

    async def get_history(
        self, user_id: int, provider_type: str
    ) -> List[AIMessage]:
        """Get active session history from database.

        Args:
            user_id: User ID.
            provider_type: Provider type.

        Returns:
            List of messages in chronological order.
        """
        if not db.is_connected:
            return []

        try:
            rows = await db.fetch(
                """
                SELECT role, content, metadata
                FROM conversations
                WHERE user_id = $1 AND provider_type = $2 AND finished_at IS NULL
                ORDER BY created_at ASC
                """,
                user_id,
                provider_type,
            )

            messages = []
            for row in rows:
                metadata = json.loads(row["metadata"]) if row["metadata"] else {}
                messages.append(
                    AIMessage(
                        role=row["role"],
                        content=row["content"],
                        metadata=metadata,
                    )
                )

            logger.debug(
                f"Loaded {len(messages)} messages from DB: user={user_id}, provider={provider_type}"
            )
            return messages

        except Exception as e:
            logger.error(f"Error loading history from DB: {e}")
            return []

    async def clear_history(self, user_id: int, provider_type: str) -> None:
        """Mark active session as finished (finished_at = NOW()).

        Args:
            user_id: User ID.
            provider_type: Provider type.
        """
        if not db.is_connected:
            return

        try:
            result = await db.execute(
                """
                UPDATE conversations
                SET finished_at = NOW()
                WHERE user_id = $1 AND provider_type = $2 AND finished_at IS NULL
                """,
                user_id,
                provider_type,
            )
            logger.debug(
                f"Cleared history in DB: user={user_id}, provider={provider_type}, result={result}"
            )
        except Exception as e:
            logger.error(f"Error clearing history in DB: {e}")

    async def get_conversation_length(self, user_id: int, provider_type: str) -> int:
        """Return number of messages in active session.

        Args:
            user_id: User ID.
            provider_type: Provider type.

        Returns:
            Number of messages.
        """
        if not db.is_connected:
            return 0

        try:
            count = await db.fetchval(
                """
                SELECT COUNT(*)
                FROM conversations
                WHERE user_id = $1 AND provider_type = $2 AND finished_at IS NULL
                """,
                user_id,
                provider_type,
            )
            return count or 0
        except Exception as e:
            logger.error(f"Error counting messages in DB: {e}")
            return 0
