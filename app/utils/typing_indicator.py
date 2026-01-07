"""Utilities for loading indicators and character "typing" effects."""

import asyncio
from aiogram.types import Message
from aiogram import Bot


class TypingIndicator:
    """Class for managing loading indicators."""
    
    def __init__(self, bot: Bot, chat_id: int):
        self.bot = bot
        self.chat_id = chat_id
        self.indicator_message = None
        
    async def show_character_typing(self, character_name: str, character_emoji: str = "💬") -> None:
        """Show indicator that character is thinking."""
        try:
            typing_text = f"{character_emoji} **{character_name} думает...**"
            self.indicator_message = await self.bot.send_message(
                chat_id=self.chat_id,
                text=typing_text,
                parse_mode="Markdown"
            )
        except Exception:
            # If failed to show indicator - not critical
            pass
    
    async def show_character_listening(self, character_name: str, character_emoji: str = "🎧") -> None:
        """Show indicator that character is listening to audio."""
        try:
            listening_text = f"{character_emoji} **{character_name} слушает аудио...**"
            self.indicator_message = await self.bot.send_message(
                chat_id=self.chat_id,
                text=listening_text,
                parse_mode="Markdown"
            )
        except Exception:
            # If failed to show indicator - not critical
            pass
    
    async def show_analysis_indicator(self) -> None:
        """Show dialogue analysis indicator."""
        try:
            analysis_text = "🔍 **Анализирую диалог...**\n\n⏳ Это займет несколько секунд"
            self.indicator_message = await self.bot.send_message(
                chat_id=self.chat_id,
                text=analysis_text,
                parse_mode="Markdown"
            )
        except Exception:
            # If failed to show indicator - not critical
            pass
    
    async def hide_indicator(self) -> None:
        """Hide loading indicator."""
        if self.indicator_message:
            try:
                await self.bot.delete_message(
                    chat_id=self.chat_id,
                    message_id=self.indicator_message.message_id
                )
            except Exception:
                # Message already deleted or unavailable - ignore
                pass
            finally:
                self.indicator_message = None


async def with_typing_indicator(
    bot: Bot, 
    chat_id: int, 
    character_name: str, 
    character_emoji: str,
    async_operation
) -> any:
    """
    Execute asynchronous operation with character thinking indicator.
    
    Args:
        bot: Bot instance
        chat_id: Chat ID
        character_name: Character name
        character_emoji: Character emoji
        async_operation: Async function to execute
    
    Returns:
        Result of async_operation execution
    """
    indicator = TypingIndicator(bot, chat_id)
    
    try:
        # Show thinking indicator
        await indicator.show_character_typing(character_name, character_emoji)
        
        # Small delay for visual effect
        await asyncio.sleep(0.5)
        
        # Execute operation
        result = await async_operation()
        
        return result
        
    finally:
        # Always hide indicator
        await indicator.hide_indicator()


async def with_listening_indicator(
    bot: Bot, 
    chat_id: int, 
    character_name: str, 
    character_emoji: str,
    async_operation
) -> any:
    """
    Execute asynchronous operation with character listening audio indicator.
    
    Args:
        bot: Bot instance
        chat_id: Chat ID
        character_name: Character name
        character_emoji: Character emoji
        async_operation: Async function to execute
    
    Returns:
        Result of async_operation execution
    """
    indicator = TypingIndicator(bot, chat_id)
    
    try:
        # Show listening indicator
        await indicator.show_character_listening(character_name, character_emoji)
        
        # Small delay for visual effect
        await asyncio.sleep(0.3)
        
        # Execute operation
        result = await async_operation()
        
        return result
        
    finally:
        # Always hide indicator
        await indicator.hide_indicator()


async def with_analysis_indicator(
    bot: Bot,
    chat_id: int,
    async_operation
) -> any:
    """
    Execute asynchronous operation with analysis indicator.
    
    Args:
        bot: Bot instance
        chat_id: Chat ID
        async_operation: Async function to execute
    
    Returns:
        Result of async_operation execution
    """
    indicator = TypingIndicator(bot, chat_id)
    
    try:
        # Show analysis indicator
        await indicator.show_analysis_indicator()
        
        # Small delay for visual effect
        await asyncio.sleep(0.8)
        
        # Execute operation
        result = await async_operation()
        
        return result
        
    finally:
        # Always hide indicator
        await indicator.hide_indicator()
