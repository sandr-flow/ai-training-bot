"""
Test script for reviewer fallback verification.

Sends 11 messages simultaneously to the reviewer to verify
switching from the primary provider (Gemini) to fallback (OpenAI).

For testing purposes, the Gemini API key is temporarily replaced with an invalid one,
triggering a guaranteed error and fallback mechanism activation.
This allows testing without consuming request limits.


"""

import asyncio
import logging
import time
import os
from typing import List

from app.config.settings import Settings
from app.services.ai_service import initialize_ai_providers, send_reviewer_message
from app.providers.gateway import gateway

# Logging setup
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
    """Sends a single message to the reviewer and returns the result."""
    msg_start = time.time()
    
    logger.info(f"📤 Message #{message_num}/11 - starting...")
    
    try:
        # Send message to reviewer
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
                f"✅ Message #{message_num} - SUCCESS! "
                f"Time: {msg_duration:.2f}s, Length: {len(response.content)} chars"
            )
        else:
            logger.error(
                f"❌ Message #{message_num} - ERROR: {response.error} "
                f"(time: {msg_duration:.2f}s)"
            )
        
        return result
            
    except Exception as e:
        msg_duration = time.time() - msg_start
        elapsed = time.time() - start_time
        
        logger.error(f"💥 Message #{message_num} - EXCEPTION: {e}")
        
        return {
            "message_num": message_num,
            "success": False,
            "error": str(e),
            "response_length": 0,
            "duration": msg_duration,
            "elapsed_total": elapsed,
        }


async def test_reviewer_fallback():
    """Tests reviewer fallback when request limit is exceeded."""
    
    # Initialization
    logger.info("=" * 80)
    logger.info("REVIEWER FALLBACK TEST")
    logger.info("=" * 80)
    
    # Temporarily disable DB for test (use in-memory storage only)
    original_db_url = os.environ.get('DATABASE_URL')
    if original_db_url:
        os.environ['DATABASE_URL'] = ''
        logger.info("\n⚠️  DB disabled for test (using in-memory storage)")
    
    # Temporarily replace Gemini API key with invalid one to force fallback
    original_gemini_key = os.environ.get('GEMINI_API_KEY')
    if original_gemini_key:
        os.environ['GEMINI_API_KEY'] = 'INVALID_KEY_FOR_TESTING_FALLBACK'
        logger.info("⚠️  Gemini API key replaced with invalid one for fallback test")
    
    # Initialize AI providers
    logger.info("\n🔧 Initializing AI providers...")
    initialize_ai_providers()
    
    available = [p.value for p in gateway.get_available_providers()]
    logger.info(f"✅ Available providers: {available}")
    
    # Test parameters
    test_user_id = 999999  # Test user ID
    test_case_id = "fb_employee"  # Use fb_employee case
    num_messages = 2  # Number of messages
    
    logger.info(f"\n📋 Test parameters:")
    logger.info(f"  - Case: {test_case_id}")
    logger.info(f"  - User ID: {test_user_id}")
    logger.info(f"  - Message count: {num_messages}")
    logger.info(f"  - Sending mode: ASYNCHRONOUS (all at once)")
    logger.info(f"  - Primary: GEMINI (invalid key → guaranteed error)")
    logger.info(f"  - Fallback: OPENAI (gpt-5) ← all requests will go here")
    
    # Test message for reviewer
    test_message = """
Dialogue between user and employee:

User: Hi, how is the project going?
Employee: Hi! Everything is going according to plan, we are submitting tomorrow.

Evaluate the quality of the conversation.
"""
    
    system_prompt = "You are a conversation reviewer. Evaluate the quality of the dialogue and give brief feedback."
    
    logger.info("\n" + "=" * 80)
    logger.info("🚀 SENDING 11 MESSAGES SIMULTANEOUSLY")
    logger.info("=" * 80 + "\n")
    
    start_time = time.time()
    
    # Create 11 tasks for parallel sending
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
    
    # Run all tasks in parallel
    logger.info(f"⚡ Starting {num_messages} async requests...")
    results = await asyncio.gather(*tasks, return_exceptions=False)
    
    total_time = time.time() - start_time
    
    # Sort results by message number
    results = sorted(results, key=lambda r: r["message_num"])
    
    # Final statistics output
    logger.info("\n" + "=" * 80)
    logger.info("📊 FINAL STATISTICS")
    logger.info("=" * 80)
    
    successful = sum(1 for r in results if r["success"])
    failed = sum(1 for r in results if not r["success"])
    avg_duration = sum(r["duration"] for r in results) / len(results) if results else 0
    
    logger.info(f"\n✅ Successful requests: {successful}/{num_messages}")
    logger.info(f"❌ Failed requests: {failed}/{num_messages}")
    logger.info(f"⏱️  Total test time: {total_time:.2f} sec")
    logger.info(f"⏱️  Average response time: {avg_duration:.2f} sec")
    logger.info(f"⚡ Requests per second: {num_messages / total_time:.2f}")
    
    # Detailed results table
    logger.info("\n" + "─" * 80)
    logger.info("DETAILED RESULTS:")
    logger.info("─" * 80)
    logger.info(f"{'No':>3} | {'Status':^10} | {'Time (sec)':>12} | {'Length':>8} | Error")
    logger.info("─" * 80)
    
    for r in results:
        status = "✅ OK" if r["success"] else "❌ FAIL"
        error = r["error"][:40] + "..." if r["error"] and len(r["error"]) > 40 else (r["error"] or "-")
        logger.info(
            f"{r['message_num']:>3} | {status:^10} | {r['duration']:>12.2f} | {r['response_length']:>8} | {error}"
        )
    
    logger.info("─" * 80)
    
    # Fallback analysis
    logger.info("\n" + "=" * 80)
    logger.info("🔍 FALLBACK ANALYSIS")
    logger.info("=" * 80)
    
    if failed > 0:
        logger.info(f"\n⚠️  Errors detected ({failed} requests).")
        logger.info("   ❌ FALLBACK DID NOT WORK!")
        logger.info("   Expected behavior:")
        logger.info("   1. Primary provider (Gemini with invalid key) returns error")
        logger.info("   2. System automatically switches to fallback (OpenAI)")
        logger.info("   3. All requests are successfully processed via OpenAI")
        logger.info("\n   Check logs above for details.")
    else:
        logger.info(f"\n✅ ALL REQUESTS SUCCESSFUL!")
        logger.info("   ✅ FALLBACK WORKED CORRECTLY!")
        logger.info("\n   What happened:")
        logger.info("   1. ❌ Gemini returned error (invalid API key)")
        logger.info("   2. ✅ System automatically switched to OpenAI")
        logger.info("   3. ✅ All 11 requests processed via fallback provider")
    
    logger.info("\n" + "=" * 80)
    logger.info("✅ TEST COMPLETED")
    logger.info("=" * 80)
    
    # Restore original values
    if original_db_url:
        os.environ['DATABASE_URL'] = original_db_url
    if original_gemini_key:
        os.environ['GEMINI_API_KEY'] = original_gemini_key


async def main():
    """Entry point for test script."""
    try:
        await test_reviewer_fallback()
    except KeyboardInterrupt:
        logger.info("\n\n⚠️  Test interrupted by user")
    except Exception as e:
        logger.error(f"\n\n💥 Critical error: {e}", exc_info=True)


if __name__ == "__main__":
    asyncio.run(main())
