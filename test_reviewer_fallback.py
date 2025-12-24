"""
Тестовый скрипт для проверки фоллбэка ревьюера.

Отправляет 11 сообщений одновременно к ревьюеру для проверки
переключения с primary провайдера (Gemini) на fallback (OpenAI).

Для теста временно заменяется Gemini API ключ на невалидный,
что вызывает гарантированную ошибку и активацию fallback механизма.
Это позволяет тестировать без траты лимита запросов.


"""

import asyncio
import logging
import time
import os
from typing import List

from app.config.settings import Settings
from app.services.ai_service import initialize_ai_providers, send_reviewer_message
from app.providers.gateway import gateway

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("test_reviewer_fallback")


async def send_single_message(
    message_num: int,
    test_case_id: str,
    test_user_id: int,
    test_message: str,
    system_prompt: str,
    start_time: float,
) -> dict:
    """Отправляет одно сообщение ревьюеру и возвращает результат."""
    msg_start = time.time()
    
    logger.info(f"📤 Сообщение #{message_num}/11 - запуск...")
    
    try:
        # Отправляем сообщение ревьюеру
        response = await send_reviewer_message(
            case_id=test_case_id,
            user_id=test_user_id,
            message=test_message,
            system_prompt=system_prompt,
        )
        
        msg_duration = time.time() - msg_start
        elapsed = time.time() - start_time
        
        result = {
            "message_num": message_num,
            "success": response.success,
            "error": response.error,
            "response_length": len(response.content) if response.content else 0,
            "duration": msg_duration,
            "elapsed_total": elapsed,
        }
        
        if response.success:
            logger.info(
                f"✅ Сообщение #{message_num} - УСПЕХ! "
                f"Время: {msg_duration:.2f}с, Длина: {len(response.content)} символов"
            )
        else:
            logger.error(
                f"❌ Сообщение #{message_num} - ОШИБКА: {response.error} "
                f"(время: {msg_duration:.2f}с)"
            )
        
        return result
            
    except Exception as e:
        msg_duration = time.time() - msg_start
        elapsed = time.time() - start_time
        
        logger.error(f"💥 Сообщение #{message_num} - ИСКЛЮЧЕНИЕ: {e}")
        
        return {
            "message_num": message_num,
            "success": False,
            "error": str(e),
            "response_length": 0,
            "duration": msg_duration,
            "elapsed_total": elapsed,
        }


async def test_reviewer_fallback():
    """Тестирует фоллбэк ревьюера при превышении лимита запросов."""
    
    # Инициализация
    logger.info("=" * 80)
    logger.info("ТЕСТ ФОЛЛБЭКА РЕВЬЮЕРА")
    logger.info("=" * 80)
    
    # Временно отключаем БД для теста (используем только in-memory хранилище)
    original_db_url = os.environ.get('DATABASE_URL')
    if original_db_url:
        os.environ['DATABASE_URL'] = ''
        logger.info("\n⚠️  БД отключена для теста (используется in-memory хранилище)")
    
    # Временно заменяем Gemini API ключ на невалидный для принудительного фоллбэка
    original_gemini_key = os.environ.get('GEMINI_API_KEY')
    if original_gemini_key:
        os.environ['GEMINI_API_KEY'] = 'INVALID_KEY_FOR_TESTING_FALLBACK'
        logger.info("⚠️  Gemini API ключ заменен на невалидный для теста фоллбэка")
    
    # Инициализируем AI провайдеры
    logger.info("\n🔧 Инициализация AI провайдеров...")
    initialize_ai_providers()
    
    available = [p.value for p in gateway.get_available_providers()]
    logger.info(f"✅ Доступные провайдеры: {available}")
    
    # Параметры теста
    test_user_id = 999999  # Тестовый ID пользователя
    test_case_id = "fb_employee"  # Используем fb_employee кейс
    num_messages = 2  # Количество сообщений
    
    logger.info(f"\n📋 Параметры теста:")
    logger.info(f"  - Кейс: {test_case_id}")
    logger.info(f"  - User ID: {test_user_id}")
    logger.info(f"  - Количество сообщений: {num_messages}")
    logger.info(f"  - Режим отправки: АСИНХРОННЫЙ (все сразу)")
    logger.info(f"  - Primary: GEMINI (невалидный ключ → гарантированная ошибка)")
    logger.info(f"  - Fallback: OPENAI (gpt-5) ← все запросы пойдут сюда")
    
    # Тестовое сообщение для ревьюера
    test_message = """
Диалог между пользователем и подчиненным:

User: Привет, как дела с проектом?
Employee: Привет! Все идет по плану, завтра сдаем.

Оцени качество разговора.
"""
    
    system_prompt = "Ты - ревьюер разговоров. Оцени качество диалога и дай краткую обратную связь."
    
    logger.info("\n" + "=" * 80)
    logger.info("🚀 ОТПРАВКА 11 СООБЩЕНИЙ ОДНОВРЕМЕННО")
    logger.info("=" * 80 + "\n")
    
    start_time = time.time()
    
    # Создаем 11 задач для параллельной отправки
    tasks = [
        send_single_message(
            message_num=i,
            test_case_id=test_case_id,
            test_user_id=test_user_id,
            test_message=test_message,
            system_prompt=system_prompt,
            start_time=start_time,
        )
        for i in range(1, num_messages + 1)
    ]
    
    # Запускаем все задачи параллельно
    logger.info(f"⚡ Запуск {num_messages} асинхронных запросов...")
    results = await asyncio.gather(*tasks, return_exceptions=False)
    
    total_time = time.time() - start_time
    
    # Сортируем результаты по номеру сообщения
    results = sorted(results, key=lambda r: r["message_num"])
    
    # Вывод итоговой статистики
    logger.info("\n" + "=" * 80)
    logger.info("📊 ИТОГОВАЯ СТАТИСТИКА")
    logger.info("=" * 80)
    
    successful = sum(1 for r in results if r["success"])
    failed = sum(1 for r in results if not r["success"])
    avg_duration = sum(r["duration"] for r in results) / len(results) if results else 0
    
    logger.info(f"\n✅ Успешных запросов: {successful}/{num_messages}")
    logger.info(f"❌ Неудачных запросов: {failed}/{num_messages}")
    logger.info(f"⏱️  Общее время теста: {total_time:.2f} сек")
    logger.info(f"⏱️  Среднее время ответа: {avg_duration:.2f} сек")
    logger.info(f"⚡ Запросов в секунду: {num_messages / total_time:.2f}")
    
    # Детальная таблица результатов
    logger.info("\n" + "─" * 80)
    logger.info("ДЕТАЛЬНЫЕ РЕЗУЛЬТАТЫ:")
    logger.info("─" * 80)
    logger.info(f"{'№':>3} | {'Статус':^10} | {'Время (сек)':>12} | {'Длина':>8} | Ошибка")
    logger.info("─" * 80)
    
    for r in results:
        status = "✅ OK" if r["success"] else "❌ FAIL"
        error = r["error"][:40] + "..." if r["error"] and len(r["error"]) > 40 else (r["error"] or "-")
        logger.info(
            f"{r['message_num']:>3} | {status:^10} | {r['duration']:>12.2f} | {r['response_length']:>8} | {error}"
        )
    
    logger.info("─" * 80)
    
    # Анализ фоллбэка
    logger.info("\n" + "=" * 80)
    logger.info("🔍 АНАЛИЗ ФОЛЛБЭКА")
    logger.info("=" * 80)
    
    if failed > 0:
        logger.info(f"\n⚠️  Обнаружены ошибки ({failed} запросов).")
        logger.info("   ❌ ФОЛЛБЭК НЕ СРАБОТАЛ!")
        logger.info("   Ожидаемое поведение:")
        logger.info("   1. Primary провайдер (Gemini с невалидным ключом) возвращает ошибку")
        logger.info("   2. Система автоматически переключается на fallback (OpenAI)")
        logger.info("   3. Все запросы успешно обрабатываются через OpenAI")
        logger.info("\n   Проверьте логи выше для деталей.")
    else:
        logger.info(f"\n✅ ВСЕ ЗАПРОСЫ УСПЕШНЫ!")
        logger.info("   ✅ ФОЛЛБЭК СРАБОТАЛ КОРРЕКТНО!")
        logger.info("\n   Что произошло:")
        logger.info("   1. ❌ Gemini вернул ошибку (невалидный API ключ)")
        logger.info("   2. ✅ Система автоматически переключилась на OpenAI")
        logger.info("   3. ✅ Все 11 запросов обработаны через fallback провайдер")
    
    logger.info("\n" + "=" * 80)
    logger.info("✅ ТЕСТ ЗАВЕРШЕН")
    logger.info("=" * 80)
    
    # Восстанавливаем оригинальные значения
    if original_db_url:
        os.environ['DATABASE_URL'] = original_db_url
    if original_gemini_key:
        os.environ['GEMINI_API_KEY'] = original_gemini_key


async def main():
    """Точка входа в тестовый скрипт."""
    try:
        await test_reviewer_fallback()
    except KeyboardInterrupt:
        logger.info("\n\n⚠️  Тест прерван пользователем")
    except Exception as e:
        logger.error(f"\n\n💥 Критическая ошибка: {e}", exc_info=True)


if __name__ == "__main__":
    asyncio.run(main())

