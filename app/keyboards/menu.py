"""Menu keyboard builders for Telegram bot."""

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from typing import List, Dict

# Centralized menu configuration
MENU_ITEMS: List[Dict[str, str]] = [
    {"id": "fb_employee", "title": "📋 Feedback to subordinate"},
    {"id": "fb_peer", "title": "👥 Feedback to colleague"},
    {"id": "career_dialog", "title": "🚀 Career dialogue"},
]

BACK_TO_MENU_TITLE: str = "🏠 Main menu"
CALLBACK_PREFIX_MENU: str = "menu:"
CALLBACK_NAV_MENU: str = "nav:menu"
CALLBACK_NAV_RATE: str = "nav:rate"
CALLBACK_NAV_HELP: str = "nav:help"
CALLBACK_NAV_FAQ: str = "nav:faq"

# Case-specific controls
CALLBACK_CASE_PREFIX: str = "case:"
CALLBACK_CASE_RESTART_TEMPLATE: str = CALLBACK_CASE_PREFIX + "{case_id}:restart"
CALLBACK_CASE_REVIEW_TEMPLATE: str = CALLBACK_CASE_PREFIX + "{case_id}:review"

# For backward compatibility with existing code
CALLBACK_CASE_RESTART: str = "case:fb_employee:restart"
CALLBACK_CASE_REVIEW: str = "case:fb_employee:review"

# Case action callbacks
CALLBACK_CASE_START: str = "start_dialog"
CALLBACK_CASE_THEORY: str = "theory"

# Reply keyboard button texts
KB_CASE_RESTART: str = "🔄 Start over"
KB_CASE_REVIEW: str = "📊 Get analysis"
KB_BACK_TO_MENU: str = "🏠 Main menu"


# Deprecated ReplyKeyboard helper functions removed; only inline UI remains


def get_main_menu_inline() -> InlineKeyboardMarkup:
    """Get main menu inline keyboard."""
    # Main cases
    rows = [
        [InlineKeyboardButton(text=item["title"], callback_data=f"{CALLBACK_PREFIX_MENU}{item['id']}")]
        for item in MENU_ITEMS
    ]
    
    # Add help buttons
    help_row = [
        InlineKeyboardButton(text="❓ FAQ", callback_data=CALLBACK_NAV_FAQ),
        InlineKeyboardButton(text="⭐ Rate bot", callback_data=CALLBACK_NAV_RATE),
    ]
    rows.append(help_row)
    
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_back_menu_inline() -> InlineKeyboardMarkup:
    """Get back to menu button."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=BACK_TO_MENU_TITLE, callback_data=CALLBACK_NAV_MENU)]]
    )


def get_case_controls_inline() -> InlineKeyboardMarkup:
    """Get case control buttons."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔄 Try again", callback_data=CALLBACK_CASE_RESTART),
                InlineKeyboardButton(text="📊 Get analysis", callback_data=CALLBACK_CASE_REVIEW),
            ],
            [InlineKeyboardButton(text=BACK_TO_MENU_TITLE, callback_data=CALLBACK_NAV_MENU)],
        ]
    )


def get_case_controls_reply() -> ReplyKeyboardMarkup:
    """Get case control reply keyboard."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=KB_CASE_RESTART), KeyboardButton(text=KB_CASE_REVIEW)],
            [KeyboardButton(text=KB_BACK_TO_MENU)]
        ],
        resize_keyboard=True,
        one_time_keyboard=False,
        is_persistent=True,
        input_field_placeholder="Enter your message...",
    )


def get_case_after_review_inline() -> InlineKeyboardMarkup:
    """Get keyboard after review."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Try again", callback_data=CALLBACK_CASE_RESTART)],
            [InlineKeyboardButton(text=BACK_TO_MENU_TITLE, callback_data=CALLBACK_NAV_MENU)],
        ]
    )


def get_case_after_review_inline_by_case(case_id: str) -> InlineKeyboardMarkup:
    """Create keyboard after review with correct callback for each case."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text="🔄 Try again", 
                callback_data=CALLBACK_CASE_RESTART_TEMPLATE.format(case_id=case_id)
            )],
            [InlineKeyboardButton(text=BACK_TO_MENU_TITLE, callback_data=CALLBACK_NAV_MENU)],
        ]
    )


def get_case_controls_inline_by_case(case_id: str) -> InlineKeyboardMarkup:
    """Create control buttons with correct callback for each case."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔄 Try again", 
                    callback_data=CALLBACK_CASE_RESTART_TEMPLATE.format(case_id=case_id)
                ),
                InlineKeyboardButton(
                    text="📊 Get analysis", 
                    callback_data=CALLBACK_CASE_REVIEW_TEMPLATE.format(case_id=case_id)
                ),
            ],
            [InlineKeyboardButton(text=BACK_TO_MENU_TITLE, callback_data=CALLBACK_NAV_MENU)],
        ]
    )


def get_case_description_inline(case_id: str) -> InlineKeyboardMarkup:
    """Create keyboard for case description with action buttons."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎬 Start training", callback_data=f"case:{case_id}:start")],
            [InlineKeyboardButton(text="📚 Study theory", callback_data=f"case:{case_id}:theory")],
            [InlineKeyboardButton(text=BACK_TO_MENU_TITLE, callback_data=CALLBACK_NAV_MENU)],
        ]
    )


def get_disabled_buttons_markup() -> InlineKeyboardMarkup:
    """Create keyboard with disabled buttons (empty)."""
    return InlineKeyboardMarkup(inline_keyboard=[])


async def disable_previous_buttons(message, bot=None):
    """Disable inline buttons in message, replacing with empty keyboard."""
    if not message:
        return
    
    try:
        # Use bot from message if not passed separately
        if bot is None:
            bot = message.bot
            
        await bot.edit_message_reply_markup(
            chat_id=message.chat.id,
            message_id=message.message_id,
            reply_markup=get_disabled_buttons_markup()
        )
    except Exception:
        # Ignore errors (message may have been already changed or deleted)
        pass


async def remove_reply_keyboard(message):
    """Hide reply keyboard without leaving visible messages in chat."""
    from aiogram.types import ReplyKeyboardRemove
    import asyncio
    try:
        # Send non-breaking space and immediately delete message
        tmp = await message.answer("\u00A0", reply_markup=ReplyKeyboardRemove())
        # Give client time to apply keyboard removal
        await asyncio.sleep(0.4)
        try:
            await message.bot.delete_message(chat_id=tmp.chat.id, message_id=tmp.message_id)
        except Exception:
            # If deletion failed — just ignore, not critical
            pass
    except Exception:
        # If sending failed — skip to not break flow
        pass


async def disable_buttons_by_id(bot, chat_id: int, message_id: int) -> None:
    """Disable inline buttons on message by id."""
    try:
        await bot.edit_message_reply_markup(chat_id=chat_id, message_id=message_id, reply_markup=get_disabled_buttons_markup())
    except Exception:
        # Message already changed/deleted — skip
        pass
