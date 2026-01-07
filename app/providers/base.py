"""Base abstract class for all AI providers."""

from abc import ABC, abstractmethod
from typing import List, Dict, Optional, Any, TYPE_CHECKING
from enum import Enum

if TYPE_CHECKING:
    from app.storage.base import ConversationStorage


class ProviderType(Enum):
    """AI provider types."""
    OPENAI = "openai"
    CLAUDE = "claude"
    GEMINI = "gemini"
    YANDEX = "yandex"


class AIMessage:
    """Universal message structure."""
    
    def __init__(self, role: str, content: str, metadata: Optional[Dict[str, Any]] = None):
        self.role = role  # "system", "user", "assistant"
        self.content = content
        self.metadata = metadata or {}


class AIResponse:
    """Universal AI response structure."""
    
    def __init__(
        self, 
        content: str, 
        success: bool = True, 
        error: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.content = content
        self.success = success
        self.error = error
        self.metadata = metadata or {}


class BaseAIProvider(ABC):
    """Base class for all AI providers."""
    
    def __init__(self, api_key: str, model: str, storage: Optional["ConversationStorage"] = None):
        self.api_key = api_key
        self.model = model
        self.storage = storage
        # Backwards compatibility: use memory if storage not provided
        self.conversations: Dict[int, List[AIMessage]] = {}
    
    @property
    @abstractmethod
    def provider_type(self) -> ProviderType:
        """Provider type."""
        pass
    
    @abstractmethod
    async def send_message(
        self, 
        user_id: int, 
        message: str, 
        system_prompt: Optional[str] = None,
        model_override: Optional[str] = None
    ) -> AIResponse:
        """Send a message and return response.
        
        Args:
            user_id: User ID for history tracking.
            message: User message.
            system_prompt: System prompt (optional).
            model_override: Force specific model for request (optional).
            
        Returns:
            AIResponse with provider response.
        """
        pass
    
    @abstractmethod
    async def send_messages(
        self, 
        user_id: int, 
        messages: List[AIMessage]
    ) -> AIResponse:
        """Send a list of messages and return response.
        
        Args:
            user_id: User ID.
            messages: List of messages.
            
        Returns:
            AIResponse with provider response.
        """
        pass
    
    async def clear_conversation(self, user_id: int) -> None:
        """Clear conversation history for user."""
        if self.storage:
            await self.storage.clear_history(user_id, self.provider_type.value)
        else:
            # Fallback to memory
            if user_id in self.conversations:
                del self.conversations[user_id]
    
    async def get_conversation_length(self, user_id: int) -> int:
        """Return number of messages in conversation."""
        if self.storage:
            return await self.storage.get_conversation_length(user_id, self.provider_type.value)
        else:
            return len(self.conversations.get(user_id, []))
    
    async def add_message_to_history(self, user_id: int, message: AIMessage) -> None:
        """Add message to history."""
        if self.storage:
            await self.storage.save_message(user_id, self.provider_type.value, message)
        else:
            # Fallback to memory
            if user_id not in self.conversations:
                self.conversations[user_id] = []
            self.conversations[user_id].append(message)
    
    async def get_conversation_history(self, user_id: int) -> List[AIMessage]:
        """Get conversation history."""
        if self.storage:
            return await self.storage.get_history(user_id, self.provider_type.value)
        else:
            return self.conversations.get(user_id, [])
