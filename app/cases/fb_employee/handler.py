"""Handler for case 'Feedback to Employee'.

Contains current AI Demo logic (PROVD dialogue), menu button launch
and voice message support (transcription via gpt-4o-transcribe).
"""

import json
import logging
import asyncio
from io import BytesIO
from aiogram import Router, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove

from app.services.transcription_service import transcribe_voice_ogg
from app.services.validation_service import validator, ValidationError

from app.metrics import measure
from app.services.ai_service import (
    clear_case_conversations,
    send_dialogue_message,
    send_reviewer_message,
)
from app.utils.typing_indicator import with_typing_indicator, with_analysis_indicator, with_listening_indicator
from app.utils.case_stats import (
    mark_case_started,
    mark_case_completed,
    mark_case_out_of_moves,
    mark_case_auto_finished,
)
from app.repositories.case_stats import has_any_completed
from app.utils.rating_flow import send_survey_invitation
from app.repositories.rating_invites import acquire_rating_invite_lock
from app.keyboards.menu import (
    CALLBACK_PREFIX_MENU,
    CALLBACK_CASE_RESTART,
    CALLBACK_CASE_REVIEW,
    KB_CASE_RESTART,
    KB_CASE_REVIEW,
    KB_BACK_TO_MENU,
    get_case_controls_reply,
    get_case_after_review_inline,
    get_case_after_review_inline_by_case,
    get_case_controls_inline_by_case,
    get_case_description_inline,
    disable_previous_buttons,
    disable_buttons_by_id,
)
from app.texts import Texts
from .config import AIDemoConfig

logger = logging.getLogger(__name__)
router = Router(name="case_fb_employee")
# Key for storing last inline message id in FSM
ACTIVE_INLINE_MSG_ID_KEY = "active_inline_message_id"


def parse_ai_response(response_text: str) -> dict:
    """Parse JSON response from AI with fallback to plain text."""
    try:
        # Try to find JSON in response
        start_idx = response_text.find('{')
        end_idx = response_text.rfind('}') + 1
        
        if start_idx != -1 and end_idx > start_idx:
            json_str = response_text[start_idx:end_idx]
            parsed = json.loads(json_str)
            
            # Check required fields
            if "ReplyText" in parsed:
                return parsed
                
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning("Failed to parse AI JSON response: %s", e)
    
    # Fallback: return entire text as ReplyText
    return {
        "ReplyText": response_text,
        "Behavior": False,
        "Result": False,
        "Emotion": False,
        "Question": False,
        "Agreement": False
    }


def format_provd_response(parsed_response: dict, show_analysis: bool = False) -> str:
    """Format response for user display."""
    reply_text = parsed_response.get("ReplyText", "")
    
    if not show_analysis:
        return f"{AIDemoConfig.EVGENY_EMOJI} *Евгений:* {reply_text}"
    
    # Show PROVD analysis for admins
    analysis_parts = []
    
    for key, label in AIDemoConfig.PROVD_LABELS.items():
        status = "✅" if parsed_response.get(key, False) else "❌"
        analysis_parts.append(f"{status} {label}")
    
    analysis = "\n".join(analysis_parts)
    
    return f"""{AIDemoConfig.EVGENY_EMOJI} *Евгений:* {reply_text}

{AIDemoConfig.ANALYSIS_EMOJI} *Анализ ПРОВД:*
{analysis}"""


def parse_reviewer_response(response_text: str) -> dict:
    """Parse JSON response from reviewer with fallback."""
    try:
        # Try to find JSON in response
        start_idx = response_text.find('{')
        end_idx = response_text.rfind('}') + 1
        
        if start_idx != -1 and end_idx > start_idx:
            json_str = response_text[start_idx:end_idx]
            parsed = json.loads(json_str)
            
            # Check required fields
            if "overall" in parsed:
                return parsed
                
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning("Failed to parse reviewer JSON response: %s", e)
    
    # Fallback: simple structure with original text
    return {
        "overall": response_text,
        "goodPoints": [],
        "improvementPoints": []
    }


def format_review_response(parsed_review: dict) -> str:
    """Format final reviewer feedback for user."""
    overall = parsed_review.get("overall", "")
    good_points = parsed_review.get("goodPoints", [])
    improvement_points = parsed_review.get("improvementPoints", [])
    
    # Build formatted message
    message_parts = [
        AIDemoConfig.REVIEW_TITLE,
        AIDemoConfig.REVIEW_OVERALL_LABEL.format(overall=overall)
    ]
    
    if good_points:
        message_parts.append(AIDemoConfig.REVIEW_GOOD_POINTS_LABEL)
        for i, point in enumerate(good_points, 1):
            message_parts.append(f"{i}. {point}")
        message_parts.append("")
    
    if improvement_points:
        message_parts.append(AIDemoConfig.REVIEW_IMPROVEMENT_LABEL)
        for i, point in enumerate(improvement_points, 1):
            message_parts.append(f"{i}. {point}")
        message_parts.append("")
    
    message_parts.append(AIDemoConfig.REVIEW_RESTART_MESSAGE)
    
    return "\n".join(message_parts)


def extract_dialogue_text(dialogue_entries: list) -> str:
    """Extract dialogue only for reviewer (without PROVD analysis)."""
    dialogue_lines = []
    for entry in dialogue_entries:
        role = entry.get("role", "")
        text = entry.get("text", "")
        if role and text:
            dialogue_lines.append(f"{role}: {text}")
    return "\n\n".join(dialogue_lines)


async def perform_dialogue_review(dialogue_entries: list, session_id: str) -> str:
    """Call reviewer to analyze completed dialogue."""
    
    try:
        # Extract clean dialogue without PROVD analysis
        dialogue_text = extract_dialogue_text(dialogue_entries)
        
        if not dialogue_text.strip():
            return AIDemoConfig.ERROR_SHORT_DIALOGUE
        
        # Format prompt for reviewer
        reviewer_prompt = AIDemoConfig.get_reviewer_prompt(dialogue_text)
        
        # Send to new reviewer session
        logger.info(
            "Reviewer call: session=%s_review, dialogue_len=%d, prompt_len=%d",
            session_id,
            len(dialogue_text or ""),
            len(reviewer_prompt or ""),
        )
        
        # Use separate session for reviewer (clear context)
        reviewer_user_id = int(session_id.split(':')[0]) + 999999  # Separate ID for reviewer
        await clear_case_conversations(AIDemoConfig.CASE_ID, reviewer_user_id)
        
        response = await send_reviewer_message(
            case_id=AIDemoConfig.CASE_ID,
            user_id=reviewer_user_id,
            message=reviewer_prompt,
            system_prompt=AIDemoConfig.REVIEWER_SYSTEM_PROMPT,
        )
        
        if not response.success:
            return AIDemoConfig.ERROR_DIALOGUE_REVIEW.format(
                error_type="AI_Error", 
                error_message=response.error or "Не получен ответ от AI"
            )
        
        # Parse reviewer response
        parsed_review = parse_reviewer_response(response.content)
        
        # Format final response
        return format_review_response(parsed_review)
        
    except Exception as e:
        logger.error("Error in dialogue review: %s (%s)", e, type(e).__name__)
        return AIDemoConfig.ERROR_DIALOGUE_REVIEW.format(
            error_type=type(e).__name__, 
            error_message=str(e)
        )


class AIChat(StatesGroup):
    waiting_user = State()
    review_complete = State()  # State after review completion




# Start by command (keep as in demo)
@router.message(Command("aidemo"))
@measure(case=AIDemoConfig.CASE_ID, step="start")
async def ai_demo_start(message: Message, state: FSMContext) -> None:
    """Enter demo chat mode. Initialize dialogue tracking."""
    
    # CRITICAL: Clear AI context before starting new case
    await clear_case_conversations(AIDemoConfig.CASE_ID, message.from_user.id)
    
    await state.set_state(AIChat.waiting_user)
    
    # Initialize data for dialogue tracking
    await state.update_data(
        turn_count=0,
        dialogue_entries=[],
        total_provd_achieved=set(),  # For accumulating achieved PROVD components
    )
    
    await message.answer(
        AIDemoConfig.get_start_message(), 
        parse_mode="Markdown", 
        reply_markup=get_case_controls_reply()
    )
    
    # Send additional message about audio recording
    await message.answer(
        AIDemoConfig.AUDIO_PROMPT_MESSAGE,
        parse_mode="Markdown"
    )


# Start by menu button - show case description
@router.callback_query(F.data == f"{CALLBACK_PREFIX_MENU}fb_employee")
@measure(case=AIDemoConfig.CASE_ID, step="show_description")
async def case_fb_employee_description(callback: CallbackQuery, state: FSMContext):
    """Show case description with action buttons."""
    if not callback.message:
        await callback.answer()
        return

    # Disable previous inline message if it was different message_id
    prev_id = (await state.get_data()).get(ACTIVE_INLINE_MSG_ID_KEY)
    if prev_id and prev_id != callback.message.message_id:
        await disable_buttons_by_id(callback.bot, callback.message.chat.id, prev_id)
    
    # Show case description with action buttons - always as new message
    msg = await callback.message.answer(
        Texts.CASE_FB_EMPLOYEE_DESCRIPTION, 
        parse_mode="Markdown",
        reply_markup=get_case_description_inline("fb_employee")
    )
    # Record new active inline message
    await state.update_data(**{ACTIVE_INLINE_MSG_ID_KEY: msg.message_id})
    await callback.answer()


# Start dialogue by "Start dialogue" button
@router.callback_query(F.data == "case:fb_employee:start")
@measure(case=AIDemoConfig.CASE_ID, step="start_dialog")
async def case_fb_employee_start_dialog(callback: CallbackQuery, state: FSMContext):
    """Start dialogue session."""
    if not callback.message:
        await callback.answer()
        return
    
    # Check that user is not in active dialogue
    current_state = await state.get_state()
    if current_state == AIChat.waiting_user:
        await callback.answer("Диалог уже активен! Завершите текущий диалог или начните заново.")
        return
    
    # Disable inline buttons on previous active message (e.g. description screen)
    data = await state.get_data()
    prev_id = data.get(ACTIVE_INLINE_MSG_ID_KEY)
    if prev_id:
        await disable_buttons_by_id(callback.bot, callback.message.chat.id, prev_id)

    # CRITICAL: Clear AI context before starting new case
    await clear_case_conversations(AIDemoConfig.CASE_ID, callback.from_user.id)
    
    await state.set_state(AIChat.waiting_user)
    await state.update_data(turn_count=0, dialogue_entries=[], total_provd_achieved=set(), **{ACTIVE_INLINE_MSG_ID_KEY: None})
    
    # Send start message with Markdown support
    await callback.message.answer(
        AIDemoConfig.get_start_message(), 
        parse_mode="Markdown", 
        reply_markup=get_case_controls_reply()
    )
    # Case start counter
    try:
        await mark_case_started(callback.from_user.id, AIDemoConfig.CASE_ID)
    except Exception:
        pass
    
    # Send additional message about audio recording
    await callback.message.answer(
        AIDemoConfig.AUDIO_PROMPT_MESSAGE,
        parse_mode="Markdown"
    )
    await callback.answer("Диалог начат")


# Handler for "Study theory" button - sends PDF immediately
@router.callback_query(F.data == "case:fb_employee:theory")
@measure(case=AIDemoConfig.CASE_ID, step="show_theory")
async def case_fb_employee_theory(callback: CallbackQuery, state: FSMContext):
    """Send PDF memo for case 'Feedback to Employee' and return to case description."""
    if not callback.message:
        await callback.answer()
        return
    
    # Disable previous active inline message
    prev_id = (await state.get_data()).get(ACTIVE_INLINE_MSG_ID_KEY)
    if prev_id and prev_id != callback.message.message_id:
        await disable_buttons_by_id(callback.bot, callback.message.chat.id, prev_id)
    
    try:
        # Path to PDF file
        pdf_path = "static/pdfs/razgovor_s_podchinennym.pdf"
        
        # Send document
        from aiogram.types import FSInputFile
        document = FSInputFile(pdf_path)
        
        await callback.message.answer_document(
            document,
            caption="📚 *Памятка по обратной связи сотруднику*\n\nИзучи материал и применяй на практике!",
            parse_mode="Markdown"
        )
        
        await callback.answer("📄 PDF отправлен ✅")
        
    except FileNotFoundError:
        logger.error("PDF file not found: static/pdfs/razgovor_s_podchinennym.pdf")
        await callback.answer("❌ Файл не найден. Обратитесь к администратору.", show_alert=True)
    except Exception as e:
        logger.error(f"Error sending PDF: {type(e).__name__}: {e}")
        await callback.answer("❌ Ошибка при отправке файла", show_alert=True)


@router.message(Command("aidemo_stop"))
@measure(case=AIDemoConfig.CASE_ID, step="finish")
async def ai_demo_stop(message: Message, state: FSMContext) -> None:
    """Exit demo chat mode and clear conversation."""
    await clear_case_conversations(AIDemoConfig.CASE_ID, message.from_user.id)

    await state.clear()
    await message.answer(AIDemoConfig.STOP_MESSAGE, parse_mode="Markdown", reply_markup=ReplyKeyboardRemove())


async def _process_user_input(user_text: str, message: Message, state: FSMContext, is_admin: bool) -> None:
    """Common handler for dialogue step for texts from chat and from recognition."""
    session_id = f"{message.from_user.id}:{AIDemoConfig.CASE_ID}"
    # Get state data
    data = await state.get_data()
    turn_count = data.get("turn_count", 0)
    dialogue_entries = data.get("dialogue_entries", [])
    total_provd_achieved = data.get("total_provd_achieved", set())
    # Ensure this is a set (not list from FSM)
    if isinstance(total_provd_achieved, list):
        total_provd_achieved = set(total_provd_achieved)

    # Format structured prompt
    user_prompt = AIDemoConfig.get_user_prompt(user_text)

    # Send request to AI with system prompt and typing indicator
    async def ai_request():
        return await send_dialogue_message(
            case_id=AIDemoConfig.CASE_ID,
            user_id=message.from_user.id,
            message=user_prompt,
            system_prompt=AIDemoConfig.SYSTEM_PROMPT,
        )
    
    response = await with_typing_indicator(
        bot=message.bot,
        chat_id=message.chat.id,
        character_name="Евгений",
        character_emoji="💬",
        async_operation=ai_request
    )

    if not response.success:
        await message.answer(f"{AIDemoConfig.ERROR_AI_REQUEST}\nОшибка: {response.error}")
        return

    # Check that user is still in dialogue (didn't press "Main menu" while waiting)
    current_state = await state.get_state()
    if current_state != AIChat.waiting_user:
        # User left dialogue, don't send response
        return

    generated = response.content or AIDemoConfig.FALLBACK_REPLY_TEXT

    # Parse JSON response
    parsed_response = parse_ai_response(generated)
    evgeny_reply = parsed_response.get("ReplyText", "")

    # Save turn in dialogue
    dialogue_entries.append({"role": "Руководитель", "text": user_text})
    dialogue_entries.append({"role": "Евгений", "text": evgeny_reply})

    # Update PROVD flags
    provd_keys = ["Behavior", "Result", "Emotion", "Question", "Agreement"]
    for key in provd_keys:
        if parsed_response.get(key, False):
            total_provd_achieved.add(key)

    turn_count += 1

    # Update state
    await state.update_data(
        turn_count=turn_count,
        dialogue_entries=dialogue_entries,
        total_provd_achieved=total_provd_achieved,
    )

    # Format for display (analysis only for admins)
    formatted_message = format_provd_response(parsed_response, show_analysis=is_admin)

    # Check completion conditions
    all_provd_achieved = len(total_provd_achieved) >= 5 and turn_count >= 2
    max_turns_reached = turn_count >= AIDemoConfig.MAX_DIALOGUE_TURNS

    if all_provd_achieved or max_turns_reached:
        # Always send last AI response before completion and analysis messages
        await message.answer(formatted_message, parse_mode="Markdown")
        # Delay before next message
        await asyncio.sleep(1)
        
        completion_msg = (
            AIDemoConfig.COMPLETION_ALL_PROVD
            if all_provd_achieved
            else AIDemoConfig.get_completion_max_turns_message()
        )
        await message.answer(completion_msg, parse_mode="Markdown")
        # Completion counters
        try:
            # Send invitation only on first successful completion (check BEFORE increment)
            allow_invite = False
            if all_provd_achieved:
                try:
                    allow_invite = not await has_any_completed(message.from_user.id)
                except Exception:
                    allow_invite = False

            if all_provd_achieved:
                await mark_case_completed(message.from_user.id, AIDemoConfig.CASE_ID)
                await mark_case_auto_finished(message.from_user.id, AIDemoConfig.CASE_ID)
            else:
                await mark_case_out_of_moves(message.from_user.id, AIDemoConfig.CASE_ID)
                await mark_case_auto_finished(message.from_user.id, AIDemoConfig.CASE_ID)
        except Exception:
            pass
        
        # Show analysis indicator on automatic completion
        async def review_operation():
            return await perform_dialogue_review(dialogue_entries, session_id)
        
        review_result = await with_analysis_indicator(
            bot=message.bot,
            chat_id=message.chat.id,
            async_operation=review_operation
        )
        # Hide reply keyboard on completion
        await message.answer(review_result, parse_mode="Markdown", reply_markup=ReplyKeyboardRemove())
        
        # Delay before next message
        await asyncio.sleep(1)
        
        # Show inline options after review
        prev_id = (await state.get_data()).get(ACTIVE_INLINE_MSG_ID_KEY)
        if prev_id:
            await disable_buttons_by_id(message.bot, message.chat.id, prev_id)
        after_msg = await message.answer(AIDemoConfig.AFTER_REVIEW_MESSAGE, parse_mode="Markdown", reply_markup=get_case_after_review_inline())
        await state.update_data(**{ACTIVE_INLINE_MSG_ID_KEY: after_msg.message_id})
        await state.set_state(AIChat.review_complete)
        
        # AT THE VERY END send survey invitation
        try:
            if all_provd_achieved and allow_invite:
                # Ensure one-time invitation sending
                try:
                    if await acquire_rating_invite_lock(message.from_user.id):
                        await send_survey_invitation(message.bot, message.chat.id, message.from_user.id)
                except Exception:
                    pass
        except Exception:
            pass
    else:
        if AIDemoConfig.SHOW_PROGRESS_INFO:
            progress_msg = (
                f"\n\n{AIDemoConfig.PROGRESS_EMOJI} Ход {turn_count}/{AIDemoConfig.MAX_DIALOGUE_TURNS} | ПРОВД: {len(total_provd_achieved)}/5"
            )
            await message.answer(formatted_message + progress_msg, parse_mode="Markdown")
        else:
            await message.answer(formatted_message, parse_mode="Markdown")


@router.message(StateFilter(AIChat.waiting_user), F.text.len() > 0)
@measure(case=AIDemoConfig.CASE_ID, step="user_turn")
async def ai_demo_turn(message: Message, state: FSMContext, is_admin: bool) -> None:
    """Handle user text message during dialogue."""
    try:
        # Validate input text
        try:
            user_text = await validator.validate_and_process_text(message)
        except ValidationError as e:
            await message.answer(f"❌ {e.message}")
            return
        
        # Handle reply buttons
        if user_text == KB_CASE_RESTART:
            # Emulate callback button click
            await clear_case_conversations(AIDemoConfig.CASE_ID, message.from_user.id)
            await state.set_state(AIChat.waiting_user)
            await state.update_data(turn_count=0, dialogue_entries=[], total_provd_achieved=set())
            await message.answer(
                AIDemoConfig.get_start_message(), 
                parse_mode="Markdown", 
                reply_markup=get_case_controls_reply()
            )
            return
        if user_text == KB_BACK_TO_MENU:
            # Return to main menu
            await clear_case_conversations(AIDemoConfig.CASE_ID, message.from_user.id)
            await state.clear()
            from app.keyboards.menu import get_main_menu_inline
            await message.answer(
                "🏠 Главное меню",
                parse_mode="Markdown",
                reply_markup=ReplyKeyboardRemove()
            )
            await message.answer(
                "Выберите кейс для тренировки:",
                reply_markup=get_main_menu_inline()
            )
            return
        if user_text == KB_CASE_REVIEW:
            data = await state.get_data()
            dialogue_entries = data.get("dialogue_entries", [])
            session_id = f"{message.from_user.id}:{AIDemoConfig.CASE_ID}"
            
            # Increment completed on manual finish
            try:
                await mark_case_completed(message.from_user.id, AIDemoConfig.CASE_ID)
            except Exception:
                pass
            
            # Show analysis indicator on forced request
            async def review_operation():
                return await perform_dialogue_review(dialogue_entries, session_id)
            
            review_result = await with_analysis_indicator(
                bot=message.bot,
                chat_id=message.chat.id,
                async_operation=review_operation
            )
            # Hide reply keyboard and show inline options
            await message.answer(review_result, parse_mode="Markdown", reply_markup=ReplyKeyboardRemove())
            
            # Delay before next message
            await asyncio.sleep(1)
            
            prev_id = (await state.get_data()).get(ACTIVE_INLINE_MSG_ID_KEY)
            if prev_id:
                await disable_buttons_by_id(message.bot, message.chat.id, prev_id)
            after_msg = await message.answer(AIDemoConfig.AFTER_REVIEW_MESSAGE, parse_mode="Markdown", reply_markup=get_case_after_review_inline())
            await state.update_data(**{ACTIVE_INLINE_MSG_ID_KEY: after_msg.message_id})
            await state.set_state(AIChat.review_complete)
            
            # AT THE VERY END send survey invitation
            try:
                if await acquire_rating_invite_lock(message.from_user.id):
                    await send_survey_invitation(message.bot, message.chat.id, message.from_user.id)
            except Exception:
                pass
            return

        # user_text already validated above
        await _process_user_input(user_text, message, state, is_admin)
    except Exception as e:
        if is_admin:
            await message.answer(f"{AIDemoConfig.ERROR_AI_REQUEST}\nАдмин-детали: {type(e).__name__}: {e}")
        else:
            await message.answer(AIDemoConfig.ERROR_AI_REQUEST)


# Voice input: transcription -> common process
@router.message(StateFilter(AIChat.waiting_user), F.voice)
@measure(case=AIDemoConfig.CASE_ID, step="user_turn_voice")
async def ai_demo_turn_voice(message: Message, state: FSMContext, is_admin: bool) -> None:
    """Handle voice message during dialogue."""
    try:
        # Temporary disable voice message validation for robustness
        # (size/duration check disabled)
        
        logger.info(f"Voice message received: file_id={message.voice.file_id}, duration={message.voice.duration}s, size={message.voice.file_size}B")
        
        # Function for transcription with listening indicator
        async def transcription_operation():
            try:
                # Download file to memory
                logger.debug(f"Downloading voice file: {message.voice.file_id}")
                file = await message.bot.get_file(message.voice.file_id)
                buffer = BytesIO()
                await message.bot.download(file, buffer)
                logger.debug(f"File downloaded: {len(buffer.getvalue())} bytes")
                # Transcribe
                result = await transcribe_voice_ogg(buffer)
                logger.info(f"Transcription completed: got {len(result)} characters")
                return result
            except Exception as inner_e:
                logger.error(f"Error in transcription_operation: {inner_e}", exc_info=True)
                raise
        
        # Show "Evgeny is listening to audio" during transcription
        text = await with_listening_indicator(
            bot=message.bot,
            chat_id=message.chat.id,
            character_name="Евгений",
            character_emoji="🎧",
            async_operation=transcription_operation
        )
        
        logger.info(f"After listening indicator: text={repr(text[:50] if text else '')}")
        
        # Temporary disable transcribed text validation
        validated_text = (text or "").strip()
        if not validated_text:
            logger.warning(f"Empty transcription for user {message.from_user.id}")
            await message.answer("❌ Не удалось распознать голосовое. Попробуйте ещё раз.")
            return
        
        logger.info(f"Processing validated text: {validated_text[:50]}...")
        # Continue as with text (here "Evgeny is thinking..." will be shown)
        await _process_user_input(validated_text, message, state, is_admin)
    except Exception as e:
        logger.error(f"Voice turn error: {e}", exc_info=True)
        if is_admin:
            await message.answer(f"Ошибка транскрибации: {type(e).__name__}: {e}")
        else:
            await message.answer("❌ Не удалось распознать голосовое. Попробуйте ещё раз.")


@router.message(StateFilter(AIChat.review_complete))
@measure(case=AIDemoConfig.CASE_ID, step="after_review")
async def ai_demo_after_review(message: Message, state: FSMContext) -> None:
    """Handle messages after dialogue review is complete."""
    # Hide reply keyboard (show empty) and display inline options
    await message.answer(AIDemoConfig.AFTER_REVIEW_MESSAGE, parse_mode="Markdown", reply_markup=get_case_after_review_inline())


# Case control buttons
@router.callback_query(F.data.startswith("case:fb_employee:"))
async def case_controls_handler(callback: CallbackQuery, state: FSMContext):
    """Handler for all control buttons for fb_employee."""
    
    # Determine which button was pressed
    if callback.data.endswith("restart"):
        # === RESTART BUTTON ===
        await clear_case_conversations(AIDemoConfig.CASE_ID, callback.from_user.id)
        await state.clear()
        await state.set_state(AIChat.waiting_user)
        await state.update_data(
            turn_count=0, 
            dialogue_entries=[], 
            total_provd_achieved=set(),
            **{ACTIVE_INLINE_MSG_ID_KEY: None}
        )
        
        if callback.message:
            try:
                await callback.message.edit_reply_markup(reply_markup=None)
            except Exception:
                pass
            
            await callback.message.answer(
                AIDemoConfig.get_start_message(), 
                parse_mode="Markdown", 
                reply_markup=get_case_controls_inline_by_case(AIDemoConfig.CASE_ID)
            )
            
            # Send additional message about audio recording
            await callback.message.answer(
                AIDemoConfig.AUDIO_PROMPT_MESSAGE,
                parse_mode="Markdown"
            )
        await callback.answer("Диалог принудительно перезапущен")
    
    elif callback.data.endswith("review"):
        # === REVIEW BUTTON ===
        current_state = await state.get_state()
        if current_state != AIChat.waiting_user:
            await callback.answer("Анализ доступен только во время активного диалога.")
            return
        
        # Force reviewer on current dialogue
        data = await state.get_data()
        dialogue_entries = data.get("dialogue_entries", [])
        session_id = f"{callback.from_user.id}:{AIDemoConfig.CASE_ID}"
        
        # Increment completed on manual finish and send survey invitation
        try:
            await mark_case_completed(callback.from_user.id, AIDemoConfig.CASE_ID)
            if await acquire_rating_invite_lock(callback.from_user.id):
                await send_survey_invitation(callback.bot, callback.message.chat.id, callback.from_user.id)
        except Exception:
            pass
        
        # Show analysis indicator on forced request via callback
        async def review_operation():
            return await perform_dialogue_review(dialogue_entries, session_id)
        
        review_result = await with_analysis_indicator(
            bot=callback.bot,
            chat_id=callback.message.chat.id,
            async_operation=review_operation
        )
        if callback.message:
            # Disable buttons on previous inline message
            data = await state.get_data()
            prev_id = data.get(ACTIVE_INLINE_MSG_ID_KEY)
            if prev_id:
                await disable_buttons_by_id(callback.bot, callback.message.chat.id, prev_id)
            # Hide reply and show inline options
            await callback.message.answer(review_result, parse_mode="Markdown", reply_markup=ReplyKeyboardRemove())
            
            # Delay before next message
            await asyncio.sleep(1)
            
            # Show buttons after review
            prev_id = (await state.get_data()).get(ACTIVE_INLINE_MSG_ID_KEY)
            if prev_id:
                await disable_buttons_by_id(callback.bot, callback.message.chat.id, prev_id)
            after_msg = await callback.message.answer(
                AIDemoConfig.AFTER_REVIEW_MESSAGE, 
                parse_mode="Markdown", 
                reply_markup=get_case_after_review_inline_by_case(AIDemoConfig.CASE_ID)
            )
            await state.update_data(**{ACTIVE_INLINE_MSG_ID_KEY: after_msg.message_id})
            await state.set_state(AIChat.review_complete)
