"""Abstract interface for dialogue history storage."""

from abc import ABC, abstractmethod
from typing import List

from app.providers.base import AIMessage


class ConversationStorage(ABC):
    """Abstract dialogue history storage."""

    @abstractmethod
    async def save_message(
        self, user_id: int, provider_type: str, message: AIMessage
    ) -> None:
        """Save one message to history.

        Args:
            user_id: User ID.
            provider_type: Provider type (openai, gemini, etc.).
            message: Message to save.
        """
        pass

    @abstractmethod
    async def get_history(
        self, user_id: int, provider_type: str
    ) -> List[AIMessage]:
        """Get user's dialogue history with provider.

        Args:
            user_id: User ID.
            provider_type: Provider type.

        Returns:
            List of messages ordered from oldest to newest.
        """
        pass

    @abstractmethod
    async def clear_history(self, user_id: int, provider_type: str) -> None:
        """Clear dialogue history (mark session as finished).

        Args:
            user_id: User ID.
            provider_type: Provider type.
        """
        pass

    @abstractmethod
    async def get_conversation_length(self, user_id: int, provider_type: str) -> int:
        """Return number of messages in active session.

        Args:
            user_id: User ID.
            provider_type: Provider type.

        Returns:
            Number of messages.
        """
        pass
