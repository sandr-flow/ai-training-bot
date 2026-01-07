"""Error handling middleware for Telegram bot."""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, Awaitable

from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery

from app.texts import Texts


logger = logging.getLogger("errors_middleware")


class ErrorsMiddleware(BaseMiddleware):
    """Middleware for catching and handling unhandled exceptions."""
    
    async def __call__(
        self,
        handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: Dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except Exception:
            logger.exception("Unhandled exception while processing update")
            # Try to notify user unobtrusively
            try:
                if isinstance(event, CallbackQuery):
                    # Show small notification, plus try to send message if possible
                    await event.answer("Error. Please try again later.", show_alert=True)
                    if event.message:
                        await event.message.answer("An error occurred. Please try again later.")
                elif isinstance(event, Message):
                    await event.answer("An error occurred. Please try again later.")
            except Exception:
                # Don't let secondary errors crash the bot
                pass
            # Suppress error to continue bot operation
            return None
