"""Google Gemini provider for working with Google Gemini API.

Supports multimodality (text + audio).
"""

import asyncio
import logging
from typing import Optional, List
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import google.generativeai as genai

from .base import BaseAIProvider, ProviderType, AIMessage, AIResponse


logger = logging.getLogger(__name__)


class GeminiProvider(BaseAIProvider):
    """Google Gemini provider with audio support."""
    
    def __init__(self, api_key: str, model: str = "gemini-2.0-flash", storage=None):
        """Initialize Gemini provider.
        
        Args:
            api_key: API key for Google Gemini.
            model: Model to use (default gemini-2.0-flash).
            storage: Storage for dialogue history (optional).
        """
        super().__init__(api_key, model, storage)
        genai.configure(api_key=api_key)
        self.executor = ThreadPoolExecutor(max_workers=5)
    
    @property
    def provider_type(self) -> ProviderType:
        return ProviderType.GEMINI
    
    def _ask_gemini(
        self, 
        messages: list, 
        audio_bytes: Optional[BytesIO] = None,
        model_override: Optional[str] = None
    ) -> str:
        """Synchronous function for Gemini API request.
        
        Returns response text or raises exception.
        """
        model = (model_override or self.model)
        
        model_obj = genai.GenerativeModel(model)
        
        # If audio file present, add it to request
        if audio_bytes:
            audio_bytes.seek(0)
            audio_data = audio_bytes.read()
            
            # Prepare multimodal content
            contents = {
                "parts": [
                    {
                        "inline_data": {
                            "mime_type": "audio/ogg",
                            "data": audio_data
                        }
                    },
                    {"text": messages[-1].get("content", "")}
                ]
            }
            
            response = model_obj.generate_content(contents)
        else:
            # Text request (as usual)
            response = model_obj.generate_content(messages)
        
        if not response.text:
            raise ValueError("Empty response from Gemini")
        
        return response.text
    
    async def send_message(
        self, 
        user_id: int, 
        message: str, 
        system_prompt: Optional[str] = None,
        model_override: Optional[str] = None,
        audio_bytes: Optional[BytesIO] = None
    ) -> AIResponse:
        """Send message to Gemini and return response.
        
        Args:
            user_id: User ID for history tracking.
            message: User message.
            system_prompt: System prompt (optional).
            model_override: Model to use (optional).
            audio_bytes: Audio file as BytesIO (optional).
            
        Returns:
            AIResponse with Gemini response.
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
            
            # Convert to Gemini format
            messages = self._convert_to_gemini_format(history)
            
            # Execute request
            loop = asyncio.get_event_loop()
            assistant_content = await loop.run_in_executor(
                self.executor,
                lambda: self._ask_gemini(messages, audio_bytes, model_override),
            )
            
            # Add assistant response to history
            assistant_msg = AIMessage("assistant", assistant_content)
            await self.add_message_to_history(user_id, assistant_msg)
            
            return AIResponse(
                content=assistant_content,
                success=True,
                metadata={"model": (model_override or self.model), "provider": "gemini"}
            )
                
        except Exception as e:
            logger.error(f"Gemini API error: {e}")
            return AIResponse(
                content="",
                success=False,
                error=f"Gemini API error: {e}"
            )
    
    async def send_messages(self, user_id: int, messages: List[AIMessage]) -> AIResponse:
        """Send list of messages to Gemini.
        
        Args:
            user_id: User ID.
            messages: List of messages.
            
        Returns:
            AIResponse with Gemini response.
        """
        try:
            # Clear old history and save new messages
            await self.clear_conversation(user_id)
            for msg in messages:
                await self.add_message_to_history(user_id, msg)
            
            # Convert to Gemini format
            gemini_messages = self._convert_to_gemini_format(messages)
            
            # Execute request
            loop = asyncio.get_event_loop()
            assistant_content = await loop.run_in_executor(
                self.executor, 
                lambda: self._ask_gemini(gemini_messages)
            )
            
            # Add assistant response to history
            assistant_msg = AIMessage("assistant", assistant_content)
            await self.add_message_to_history(user_id, assistant_msg)
            
            return AIResponse(
                content=assistant_content,
                success=True,
                metadata={"model": self.model, "provider": "gemini"}
            )
                
        except Exception as e:
            logger.error(f"Gemini API error: {e}")
            return AIResponse(
                content="",
                success=False,
                error=f"Gemini API error: {e}"
            )
    
    def _convert_to_gemini_format(self, messages: List[AIMessage]) -> List[dict]:
        """Convert AIMessage to Gemini format."""
        gemini_messages = []
        for msg in messages:
            # Gemini doesn't support "system" role like OpenAI
            # System is specified separately via system_instruction
            if msg.role == "system":
                continue
            
            gemini_messages.append({
                "role": "user" if msg.role == "user" else "model",
                "parts": [{"text": msg.content}]
            })
        
        return gemini_messages
