"""Gateway for selecting and managing AI providers."""

import logging
from typing import Dict, Optional, Type
from enum import Enum

from .base import BaseAIProvider, ProviderType, AIResponse
from app.config.settings import Settings
import asyncio
from .openai import OpenAIProvider
from app.services.validation_service import validator, ValidationError


logger = logging.getLogger(__name__)


class AIProviderGateway:
    """Gateway for managing AI providers."""
    
    def __init__(self):
        self._providers: Dict[ProviderType, BaseAIProvider] = {}
        self._default_provider: Optional[ProviderType] = None
    
    def register_provider(
        self, 
        provider_type: ProviderType, 
        provider: BaseAIProvider,
        is_default: bool = False
    ) -> None:
        """Register a provider in the gateway.
        
        Args:
            provider_type: Provider type.
            provider: Provider instance.
            is_default: Use as default provider.
        """
        self._providers[provider_type] = provider
        
        if is_default or self._default_provider is None:
            self._default_provider = provider_type
        
        logger.info(f"Registered provider: {provider_type.value}")
    
    def get_provider(self, provider_type: Optional[ProviderType] = None) -> Optional[BaseAIProvider]:
        """Get provider by type or default provider.
        
        Args:
            provider_type: Provider type (if None, returns default provider).
            
        Returns:
            Provider instance or None.
        """
        if provider_type is None:
            provider_type = self._default_provider
        
        return self._providers.get(provider_type)
    
    def get_available_providers(self) -> list[ProviderType]:
        """Return list of available providers."""
        return list(self._providers.keys())
    
    async def send_message(
        self,
        user_id: int,
        message: str,
        system_prompt: Optional[str] = None,
        provider_type: Optional[ProviderType] = None,
        model_override: Optional[str] = None,
        audio_bytes = None
    ) -> AIResponse:
        """Send message through specified or default provider.
        
        Args:
            user_id: User ID.
            message: Message text.
            system_prompt: System prompt.
            provider_type: Provider type (if None, uses default).
            model_override: Model to use (optional).
            audio_bytes: Audio file for multimodal providers (optional).
            
        Returns:
            AIResponse with response.
        """
        logger.debug(f"Gateway.send_message: user={user_id}, provider_type={provider_type}, model={model_override}")
        
        provider = self.get_provider(provider_type)
        
        if not provider:
            available = [p.value for p in self.get_available_providers()]
            error_msg = f"Provider unavailable. Requested: {provider_type}, Available: {available}"
            logger.error(error_msg)
            return AIResponse(
                content="",
                success=False,
                error=error_msg
            )
        
        # User input validation is performed at handler level.
        # Gateway does not validate to avoid affecting system prompts/AI responses.
        validated_message = message
        validated_system_prompt = system_prompt
        
        settings = Settings()
        max_retries = max(1, settings.AI_REQUEST_MAX_RETRIES)
        timeout_sec = max(1.0, settings.AI_REQUEST_TIMEOUT_SEC)
        backoff = max(0.0, settings.AI_REQUEST_RETRY_BACKOFF_SEC)

        last_error: Exception | None = None
        for attempt in range(1, max_retries + 1):
            try:
                # Pass audio bytes for Gemini provider
                if audio_bytes and hasattr(provider, 'send_message') and provider.provider_type == ProviderType.GEMINI:
                    coro = provider.send_message(
                        user_id, 
                        validated_message, 
                        validated_system_prompt, 
                        model_override,
                        audio_bytes=audio_bytes
                    )
                else:
                    coro = provider.send_message(user_id, validated_message, validated_system_prompt, model_override)

                # Gateway-level timeout
                return await asyncio.wait_for(coro, timeout=timeout_sec)
            except Exception as e:
                last_error = e
                logger.warning(
                    "Gateway attempt %d/%d failed for provider=%s model=%s: %s",
                    attempt, max_retries, getattr(provider, 'provider_type', '?'), model_override, e,
                    exc_info=True,
                )
                if attempt < max_retries:
                    await asyncio.sleep(backoff * attempt)
                else:
                    error_msg = f"Provider error {getattr(provider, 'provider_type', '?')}: {e}"
                    return AIResponse(content="", success=False, error=error_msg)
    
    async def clear_conversation(self, user_id: int, provider_type: Optional[ProviderType] = None) -> None:
        """Clear conversation history for provider."""
        provider = self.get_provider(provider_type)
        if provider:
            await provider.clear_conversation(user_id)


# Global gateway instance
gateway = AIProviderGateway()
