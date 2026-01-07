"""In-memory dialogue history storage (for backward compatibility and tests)."""

import logging
from typing import Dict, List

from app.providers.base import AIMessage
from .base import ConversationStorage

logger = logging.getLogger(__name__)


class InMemoryStorage(ConversationStorage):
    """In-memory storage (as before)."""

    def __init__(self):
        # Key: (user_id, provider_type)
        self._conversations: Dict[tuple, List[AIMessage]] = {}

    async def save_message(
        self, user_id: int, provider_type: str, message: AIMessage
    ) -> None:
        """Save message to memory."""
        key = (user_id, provider_type)
        if key not in self._conversations:
            self._conversations[key] = []
        self._conversations[key].append(message)

    async def get_history(
        self, user_id: int, provider_type: str
    ) -> List[AIMessage]:
        """Return history from memory."""
        key = (user_id, provider_type)
        return self._conversations.get(key, [])

    async def clear_history(self, user_id: int, provider_type: str) -> None:
        """Delete history from memory."""
        key = (user_id, provider_type)
        if key in self._conversations:
            del self._conversations[key]
            logger.debug(f"Cleared in-memory history for user={user_id}, provider={provider_type}")

    async def get_conversation_length(self, user_id: int, provider_type: str) -> int:
        """Return number of messages in memory."""
        key = (user_id, provider_type)
        return len(self._conversations.get(key, []))
