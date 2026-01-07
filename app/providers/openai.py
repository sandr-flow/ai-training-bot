"""OpenAI provider for working with OpenAI API."""

import asyncio
import logging
from typing import Optional, List
from concurrent.futures import ThreadPoolExecutor

from openai import OpenAI

from .base import BaseAIProvider, ProviderType, AIMessage, AIResponse


logger = logging.getLogger(__name__)


class OpenAIProvider(BaseAIProvider):
    """OpenAI provider."""
    
    def __init__(self, api_key: str, model: str = "gpt-3.5-turbo", storage=None):
        """Initialize OpenAI provider.
        
        Args:
            api_key: API key for OpenAI.
            model: Model to use (default gpt-3.5-turbo).
            storage: Storage for dialogue history (optional).
        """
        super().__init__(api_key, model, storage)
        self.client = OpenAI(api_key=api_key)
        self.executor = ThreadPoolExecutor(max_workers=5)
        # Cache of preferred token parameter for model: "max_tokens" or "max_completion_tokens"
        self._model_tokens_param: dict[str, str] = {}
    
    @property
    def provider_type(self) -> ProviderType:
        return ProviderType.OPENAI
    
    def _ask_gpt(self, messages: list, model_override: Optional[str] = None) -> Optional[str]:
        """Synchronous function for OpenAI API request."""
        model = (model_override or self.model)
        # Explicit branch for GPT-5 family: first without limit (let server decide),
        # then try max_completion_tokens, and only then general auto-detect
        model_lc = (model or "").lower()
        if model_lc.startswith("gpt-5"):
            try:
                response = self.client.chat.completions.create(
                    model=model,
                    messages=messages,
                    reasoning_effort="low",
                )
                self._model_tokens_param[model] = "none"
                return response.choices[0].message.content
            except Exception as e:
                # Try with max_completion_tokens
                try:
                    response = self.client.chat.completions.create(
                        model=model,
                        messages=messages,
                        max_completion_tokens=500,
                        reasoning_effort="low",
                    )
                    self._model_tokens_param[model] = "max_completion_tokens"
                    return response.choices[0].message.content
                except Exception as e2:
                    logger.warning("OpenAI API gpt-5 branch fallback failed: %s", e2)
                    # Fall through to universal attempt/fallback

        preferred = self._model_tokens_param.get(model)

        def _call_with(param_name: str):
            if param_name == "max_completion_tokens":
                return self.client.chat.completions.create(
                    model=model,
                    messages=messages,
                    max_completion_tokens=500,
                    reasoning_effort="low",
                )
            else:
                return self.client.chat.completions.create(
                    model=model,
                    messages=messages,
                    max_tokens=500,
                    reasoning_effort="low",
                )

        # If preference is already known, use it without trial request
        if preferred in {"max_tokens", "max_completion_tokens"}:
            try:
                response = _call_with(preferred)
                return response.choices[0].message.content
            except Exception as e:
                # Reset preference and fall through to auto-detect below
                logger.warning(
                    "Resetting token param cache for model %s due to error: %s",
                    model,
                    e,
                )
                self._model_tokens_param.pop(model, None)

        # Auto-detect: first max_tokens, on 400 switch and cache
        try:
            response = _call_with("max_tokens")
            self._model_tokens_param[model] = "max_tokens"
            return response.choices[0].message.content
        except Exception as e_first:
            try:
                response = _call_with("max_completion_tokens")
                self._model_tokens_param[model] = "max_completion_tokens"
                return response.choices[0].message.content
            except Exception as e_second:
                logger.error(
                    "OpenAI API error: first=%s; retry(max_completion_tokens)=%s",
                    e_first,
                    e_second,
                )
                return None
    
    async def send_message(
        self, 
        user_id: int, 
        message: str, 
        system_prompt: Optional[str] = None,
        model_override: Optional[str] = None
    ) -> AIResponse:
        """Send message to OpenAI and return response.
        
        Args:
            user_id: User ID for history tracking.
            message: User message.
            system_prompt: System prompt (optional).
            
        Returns:
            AIResponse with OpenAI response.
        """
        try:
            # Get conversation history from storage or memory
            history = await self.get_conversation_history(user_id)
            
            # If first message and system prompt exists
            if not history and system_prompt:
                system_msg = AIMessage("system", system_prompt)
                await self.add_message_to_history(user_id, system_msg)
                history = await self.get_conversation_history(user_id)
            
            # Add user message to history
            user_msg = AIMessage("user", message)
            await self.add_message_to_history(user_id, user_msg)
            
            # Get updated history
            history = await self.get_conversation_history(user_id)
            
            # Convert to OpenAI format
            messages = self._convert_to_openai_format(history)
            
            # Execute request
            loop = asyncio.get_event_loop()
            error_msg = None
            try:
                assistant_content = await loop.run_in_executor(
                    self.executor,
                    lambda: self._ask_gpt(messages, model_override),
                )
            except Exception as e:
                logger.error(f"OpenAI API error: {e}")
                error_msg = str(e)
                assistant_content = None
            
            if assistant_content:
                # Add assistant response to history
                assistant_msg = AIMessage("assistant", assistant_content)
                await self.add_message_to_history(user_id, assistant_msg)
                
                return AIResponse(
                    content=assistant_content,
                    success=True,
                    metadata={"model": (model_override or self.model), "provider": "openai"}
                )
            else:
                return AIResponse(
                    content="",
                    success=False,
                    error=error_msg or "Empty response from OpenAI"
                )
                
        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            return AIResponse(
                content="",
                success=False,
                error=f"OpenAI API error: {e}"
            )
    
    async def send_messages(self, user_id: int, messages: List[AIMessage]) -> AIResponse:
        """Send list of messages to OpenAI.
        
        Args:
            user_id: User ID.
            messages: List of messages.
            
        Returns:
            AIResponse with OpenAI response.
        """
        try:
            # Clear old history and save new messages
            await self.clear_conversation(user_id)
            for msg in messages:
                await self.add_message_to_history(user_id, msg)
            
            # Convert to OpenAI format
            openai_messages = self._convert_to_openai_format(messages)
            
            # Execute request
            loop = asyncio.get_event_loop()
            assistant_content = await loop.run_in_executor(
                self.executor, 
                self._ask_gpt, 
                openai_messages
            )
            
            if assistant_content:
                # Add assistant response to history
                assistant_msg = AIMessage("assistant", assistant_content)
                await self.add_message_to_history(user_id, assistant_msg)
                
                return AIResponse(
                    content=assistant_content,
                    success=True,
                    metadata={"model": self.model, "provider": "openai"}
                )
            else:
                return AIResponse(
                    content="",
                    success=False,
                    error="Empty response from OpenAI"
                )
                
        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            return AIResponse(
                content="",
                success=False,
                error=str(e)
            )
    
    def _convert_to_openai_format(self, messages: List[AIMessage]) -> List[dict]:
        """Convert AIMessage to OpenAI format."""
        return [
            {"role": msg.role, "content": msg.content}
            for msg in messages
        ]


# Convenient aliases for backwards compatibility
OpenAIChat = OpenAIProvider
