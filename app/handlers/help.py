"""Handlers for help commands, FAQ and command list."""

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery

from app.texts import Texts
from app.keyboards.menu import (
    get_back_menu_inline,
    CALLBACK_NAV_HELP,
    CALLBACK_NAV_FAQ
)

router = Router(name="help")


@router.message(Command("help"))
async def cmd_help(message: Message):
    """Show list of available commands."""
    await message.answer(
        Texts.HELP_COMMANDS,
        parse_mode="Markdown",
        reply_markup=get_back_menu_inline()
    )


@router.message(Command("faq"))
async def cmd_faq(message: Message):
    """Show frequently asked questions."""
    await message.answer(
        Texts.FAQ_CONTENT,
        parse_mode="Markdown",
        reply_markup=get_back_menu_inline()
    )


@router.callback_query(F.data == CALLBACK_NAV_HELP)
async def nav_help(callback: CallbackQuery):
    """Handle 'Commands' button in menu."""
    if not callback.message:
        await callback.answer()
        return
    
    try:
        await callback.message.edit_text(
            Texts.HELP_COMMANDS,
            parse_mode="Markdown",
            reply_markup=get_back_menu_inline()
        )
    except Exception:
        # If edit failed, send new message
        await callback.message.answer(
            Texts.HELP_COMMANDS,
            parse_mode="Markdown",
            reply_markup=get_back_menu_inline()
        )
    
    await callback.answer()


@router.callback_query(F.data == CALLBACK_NAV_FAQ)
async def nav_faq(callback: CallbackQuery):
    """Handle 'FAQ' button in menu."""
    if not callback.message:
        await callback.answer()
        return
    
    try:
        await callback.message.edit_text(
            Texts.FAQ_CONTENT,
            parse_mode="Markdown",
            reply_markup=get_back_menu_inline()
        )
    except Exception:
        # If edit failed, send new message
        await callback.message.answer(
            Texts.FAQ_CONTENT,
            parse_mode="Markdown",
            reply_markup=get_back_menu_inline()
        )
    
    await callback.answer()
