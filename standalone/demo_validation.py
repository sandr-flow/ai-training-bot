#!/usr/bin/env python3
"""
Quick demo of validation system with interactive examples.
Shows how validation works in real-time.
"""

import sys
import time
from pathlib import Path

# Add project root directory to PATH
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Import standalone validator
from standalone_validation_test import StandaloneValidator, ValidationError


def print_header():
    """Prints demo header."""
    print("🎬 DEMO: Input Validation System")
    print("=" * 55)
    print("💡 Safe - no API requests!")
    print("🎯 Demonstrates real validation work")
    print("=" * 55)
    print()


def demo_text_validation():
    """Demonstrates text validation."""
    validator = StandaloneValidator()
    
    print("📝 DEMO: Text Message Validation")
    print("-" * 40)
    
    test_texts = [
        ("✅ Normal text", "Hello! How are you? I want to take the training."),
        ("❌ Empty message", ""),
        ("❌ Too long", "A" * 100 + "... (imagine 4000+ chars here)"),
        ("❌ Spam", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
        ("✅ With emoji", "Great! 😊 Waiting for reply! 🚀"),
        ("❌ Many lines", "\n".join([f"Line {i}" for i in range(15)]) + "\n... (imagine 50+ lines)"),
    ]
    
    for status, text in test_texts:
        print(f"\n{status} Testing: '{text[:50]}{'...' if len(text) > 50 else ''}'")
        
        try:
            result = validator.validate_text(text)
            print(f"   ✅ Accepted: '{result[:40]}{'...' if len(result) > 40 else ''}'")
            print(f"   📏 Length: {len(result)} chars, lines: {len(result.split(chr(10)))}")
        except ValidationError as e:
            print(f"   ❌ Rejected: {e.message}")
        
        time.sleep(0.5)  # Small pause for readability


def demo_voice_validation():
    """Demonstrates voice file validation."""
    validator = StandaloneValidator()
    
    print("\n\n🎤 DEMO: Voice Message Validation")
    print("-" * 40)
    
    test_voices = [
        ("✅ Normal file", 1.5 * 1024 * 1024, 30.0),  # 1.5MB, 30 sec
        ("✅ Short message", 0.5 * 1024 * 1024, 5.0),  # 0.5MB, 5 sec
        ("❌ Too big", 30 * 1024 * 1024, 60.0),  # 30MB, 60 sec  
        ("❌ Too long", 2 * 1024 * 1024, 400.0),  # 2MB, 400 sec
        ("❌ Too short", 1024, 0.1),  # 1KB, 0.1 sec
        ("✅ Borderline case", 25 * 1024 * 1024, 300.0),  # 25MB, 300 sec
    ]
    
    for status, size_bytes, duration in test_voices:
        size_mb = size_bytes / (1024 * 1024)
        print(f"\n{status} File: {size_mb:.1f}MB, {duration}sec")
        
        try:
            validator.validate_voice_file(int(size_bytes), duration)
            print(f"   ✅ Accepted: size and duration within limits")
        except ValidationError as e:
            print(f"   ❌ Rejected: {e.message}")
        
        time.sleep(0.3)


def demo_rate_limiting():
    """Demonstrates rate limiting works."""
    validator = StandaloneValidator()
    
    print("\n\n⏰ DEMO: Rate Limiting (request frequency limit)")
    print("-" * 40)
    
    user_id = 12345
    print(f"👤 User {user_id} sends many messages in a row...")
    print(f"📊 Limit: {validator.settings.MAX_REQUESTS_PER_MINUTE} requests/minute")
    
    for i in range(validator.settings.MAX_REQUESTS_PER_MINUTE + 3):
        try:
            validator._check_rate_limit(user_id)
            if i < 5 or i % 5 == 0:  # Show first 5 and every 5th
                print(f"   ✅ Request {i+1}: allowed")
        except ValidationError as e:
            print(f"   ❌ Request {i+1}: blocked - {e.message}")
            break
        
        if i == 4:
            print("   ... (skipping intermediate requests)")
    
    print("💡 Rate limiting protects against spam and abuse!")


def demo_transcription():
    """Demonstrates transcription validation."""
    validator = StandaloneValidator()
    
    print("\n\n📜 DEMO: Transcribed Text Validation")
    print("-" * 40)
    print("💡 Spam checks are disabled for transcription")
    
    test_transcriptions = [
        ("✅ Clean speech", "Welcome to our training service"),
        ("✅ With artifacts", "umm... well... generally... want... like... to know"),
        ("✅ Informal", "yeah, got it, thanks, will do"),
        ("❌ Empty", ""),
        ("❌ Too long", "word " * 1000 + "... (imagine 4000+ chars)"),
    ]
    
    for status, text in test_transcriptions:
        print(f"\n{status} Transcription: '{text[:50]}{'...' if len(text) > 50 else ''}'")
        
        try:
            result = validator.validate_transcribed_text(text)
            print(f"   ✅ Accepted: '{result[:40]}{'...' if len(result) > 40 else ''}'")
        except ValidationError as e:
            print(f"   ❌ Rejected: {e.message}")
        
        time.sleep(0.4)


def demo_real_scenarios():
    """Demonstrates real usage scenarios."""
    validator = StandaloneValidator()
    
    print("\n\n🎭 DEMO: Real Usage Scenarios")
    print("-" * 40)
    
    scenarios = [
        ("Normal dialogue", "Hi! I want to take the feedback course."),
        ("Long question", "Hello! Could you please tell me how to give feedback to colleagues correctly? I often have difficulties communicating, especially when I need to point out mistakes. I want to do it delicately but effectively."),
        ("Emotional message", "Very upset! 😢 Colleague failed the task on time again! How to work with this?"),
        ("Spam attempt", "Buy our services!!! Best prices!!! Call right now!!!!!!!!!!!!!!!!!!!!!!!!"),
        ("Technical error", "   "),  # spaces only
    ]
    
    for scenario_name, text in scenarios:
        print(f"\n🎬 Scenario: {scenario_name}")
        print(f"   📝 Message: '{text[:60]}{'...' if len(text) > 60 else ''}'")
        
        try:
            result = validator.validate_text(text)
            print(f"   ✅ Processing: message accepted and will be passed to AI")
            print(f"   📊 Stats: {len(result)} chars, {len(result.split())} words")
        except ValidationError as e:
            print(f"   ❌ Block: {e.message}")
            print(f"   💡 Result: user will receive a clear explanation")
        
        time.sleep(0.6)


def print_summary():
    """Prints summary of capabilities."""
    print("\n\n📋 DEMO SUMMARY")
    print("=" * 55)
    print("✅ Validation system successfully:")
    print("   • Accepts valid messages of any length (up to limit)")
    print("   • Blocks too long or empty content")
    print("   • Detects and stops spam")
    print("   • Controls size and duration of voice files")
    print("   • Limits request frequency (rate limiting)")
    print("   • Handles transcription with artifacts")
    print("   • Provides clear error messages")
    print()
    print("🛡️ LLM Protection:")
    print("   • Saves tokens by blocking invalid content")
    print("   • Prevents expensive requests with incorrect data")
    print("   • Protects against abuse and spam")
    print()
    print("💡 Ready for production use!")
    print("   • Configurable limits via .env")
    print("   • Metrics for monitoring")
    print("   • Multi-level protection (handlers → gateway → LLM)")


def main():
    """Main demo function."""
    print_header()
    
    try:
        demo_text_validation()
        demo_voice_validation()
        demo_rate_limiting()
        demo_transcription()
        demo_real_scenarios()
        print_summary()
        
        print("\n🎉 Demo completed!")
        print("💡 Run 'python standalone_validation_test.py' for full testing")
        
    except KeyboardInterrupt:
        print("\n\n👋 Demo interrupted by user")
    except Exception as e:
        print(f"\n💥 Demo error: {e}")
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
