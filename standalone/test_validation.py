#!/usr/bin/env python3
"""
Safe test script for validation system verification.
Does not use real API keys and does not make requests to LLM services.
"""

import asyncio
import sys
import os
from pathlib import Path
from io import BytesIO
from unittest.mock import Mock

# Add project root to PATH
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Mock aiogram for testing without Telegram API
class MockMessage:
    def __init__(self, text=None, voice=None, from_user_id=12345):
        self.text = text
        self.voice = voice
        self.from_user = Mock()
        self.from_user.id = from_user_id

class MockVoice:
    def __init__(self, file_size, duration):
        self.file_size = file_size
        self.duration = duration
        self.file_id = "mock_file_id"

# Import after mocking
from app.services.validation_service import InputValidator, ValidationError
from app.config.settings import Settings

class ValidationTester:
    """Class for safe validation testing."""
    
    def __init__(self):
        self.validator = InputValidator()
        self.settings = Settings()
        self.test_results = []
    
    def log_test(self, test_name: str, passed: bool, details: str = ""):
        """Logs test result."""
        status = "✅ PASS" if passed else "❌ FAIL"
        self.test_results.append((test_name, passed))
        print(f"{status} {test_name}")
        if details:
            print(f"    {details}")
    
    def test_text_validation_basic(self):
        """Test basic text validation."""
        print("\n🔤 Text Validation Testing:")
        
        # Test 1: Normal text
        try:
            result = self.validator.validate_text("Hello! How are you?")
            self.log_test("Normal text", True, f"Result: '{result}'")
        except Exception as e:
            self.log_test("Normal text", False, str(e))
        
        # Test 2: Empty text
        try:
            self.validator.validate_text("")
            self.log_test("Empty text", False, "Should have been an error")
        except ValidationError as e:
            self.log_test("Empty text", True, f"Correctly rejected: {e.message}")
        
        # Test 3: Too long text
        long_text = "A" * (self.settings.TEXT_MAX_LENGTH + 1)
        try:
            self.validator.validate_text(long_text)
            self.log_test("Too long text", False, "Should have been an error")
        except ValidationError as e:
            self.log_test("Too long text", True, f"Correctly rejected: {e.message}")
        
        # Test 4: Too many lines
        many_lines = "\n".join(["line"] * (self.settings.TEXT_MAX_LINES + 1))
        try:
            self.validator.validate_text(many_lines)
            self.log_test("Too many lines", False, "Should have been an error")
        except ValidationError as e:
            self.log_test("Too many lines", True, f"Correctly rejected: {e.message}")
        
        # Test 5: Spam (many repeating chars)
        spam_text = "a" * 60  # more than 50 repeating chars
        try:
            self.validator.validate_text(spam_text)
            self.log_test("Spam text", False, "Should have been an error")
        except ValidationError as e:
            self.log_test("Spam text", True, f"Correctly rejected: {e.message}")
    
    def test_voice_validation(self):
        """Test voice message validation."""
        print("\n🎤 Voice Validation Testing:")
        
        # Test 1: Normal voice file
        try:
            self.validator.validate_voice_file(1024 * 1024, 30.0)  # 1MB, 30 sec
            self.log_test("Normal voice file", True)
        except Exception as e:
            self.log_test("Normal voice file", False, str(e))
        
        # Test 2: File too big
        try:
            big_size = int(self.settings.VOICE_MAX_SIZE_MB * 1024 * 1024 * 1.1)  # 10% over limit
            self.validator.validate_voice_file(big_size, 30.0)
            self.log_test("File too big", False, "Should have been an error")
        except ValidationError as e:
            self.log_test("File too big", True, f"Correctly rejected: {e.message}")
        
        # Test 3: Audio too long
        try:
            self.validator.validate_voice_file(1024, self.settings.VOICE_MAX_DURATION_SEC + 10)
            self.log_test("Audio too long", False, "Should have been an error")
        except ValidationError as e:
            self.log_test("Audio too long", True, f"Correctly rejected: {e.message}")
        
        # Test 4: Audio too short
        try:
            self.validator.validate_voice_file(1024, 0.1)  # 0.1 sec
            self.log_test("Audio too short", False, "Should have been an error")
        except ValidationError as e:
            self.log_test("Audio too short", True, f"Correctly rejected: {e.message}")
    
    def test_transcription_validation(self):
        """Test transcribed text validation."""
        print("\n📝 Transcription Validation Testing:")
        
        # Test 1: Normal transcription
        try:
            result = self.validator.validate_transcribed_text("Hello, how are you?")
            self.log_test("Normal transcription", True, f"Result: '{result}'")
        except Exception as e:
            self.log_test("Normal transcription", False, str(e))
        
        # Test 2: Empty transcription
        try:
            self.validator.validate_transcribed_text("")
            self.log_test("Empty transcription", False, "Should have been an error")
        except ValidationError as e:
            self.log_test("Empty transcription", True, f"Correctly rejected: {e.message}")
        
        # Test 3: Transcription with artifacts (should not be rejected as spam)
        weird_transcription = "umm... hmm... well... sort of..."
        try:
            result = self.validator.validate_transcribed_text(weird_transcription)
            self.log_test("Transcription with artifacts", True, "Correctly accepted")
        except Exception as e:
            self.log_test("Transcription with artifacts", False, str(e))
    
    async def test_message_validation(self):
        """Test Telegram message validation."""
        print("\n💬 Message Validation Testing:")
        
        # Test 1: Normal text message
        try:
            mock_msg = MockMessage(text="Hello! How are you?")
            result = await self.validator.validate_and_process_text(mock_msg)
            self.log_test("Normal message", True, f"Result: '{result}'")
        except Exception as e:
            self.log_test("Normal message", False, str(e))
        
        # Test 2: Message without text
        try:
            mock_msg = MockMessage(text=None)
            await self.validator.validate_and_process_text(mock_msg)
            self.log_test("Message without text", False, "Should have been an error")
        except ValidationError as e:
            self.log_test("Message without text", True, f"Correctly rejected: {e.message}")
        
        # Test 3: Voice message
        try:
            mock_voice = MockVoice(1024 * 1024, 30.0)  # 1MB, 30 sec
            mock_msg = MockMessage(voice=mock_voice)
            await self.validator.validate_and_process_voice(mock_msg)
            self.log_test("Normal voice", True)
        except Exception as e:
            self.log_test("Normal voice", False, str(e))
        
        # Test 4: Message without voice
        try:
            mock_msg = MockMessage(voice=None)
            await self.validator.validate_and_process_voice(mock_msg)
            self.log_test("Message without voice", False, "Should have been an error")
        except ValidationError as e:
            self.log_test("Message without voice", True, f"Correctly rejected: {e.message}")
    
    def test_rate_limiting(self):
        """Test rate limiting (careful, does not deplete real limits)."""
        print("\n⏰ Rate Limiting Testing:")
        
        user_id = 99999  # test ID
        
        # Test: many fast requests from one user
        rate_limited = False
        try:
            for i in range(self.settings.MAX_REQUESTS_PER_MINUTE + 1):
                self.validator._check_rate_limit(user_id)
        except ValidationError as e:
            rate_limited = True
            self.log_test("Rate limiting", True, f"Blocked after {i+1} requests: {e.message}")
        
        if not rate_limited:
            self.log_test("Rate limiting", False, "Rate limit did not trigger")
    
    def test_configuration(self):
        """Test configuration."""
        print("\n⚙️ Configuration Testing:")
        
        # Check that limits are loaded correctly
        config_ok = True
        config_details = []
        
        if self.settings.TEXT_MAX_LENGTH <= 0:
            config_ok = False
            config_details.append("TEXT_MAX_LENGTH must be > 0")
        else:
            config_details.append(f"TEXT_MAX_LENGTH = {self.settings.TEXT_MAX_LENGTH}")
        
        if self.settings.VOICE_MAX_SIZE_MB <= 0:
            config_ok = False
            config_details.append("VOICE_MAX_SIZE_MB must be > 0")
        else:
            config_details.append(f"VOICE_MAX_SIZE_MB = {self.settings.VOICE_MAX_SIZE_MB}")
        
        if self.settings.MAX_REQUESTS_PER_MINUTE <= 0:
            config_ok = False
            config_details.append("MAX_REQUESTS_PER_MINUTE must be > 0")
        else:
            config_details.append(f"MAX_REQUESTS_PER_MINUTE = {self.settings.MAX_REQUESTS_PER_MINUTE}")
        
        self.log_test("Configuration", config_ok, "; ".join(config_details))
    
    def print_summary(self):
        """Prints final summary."""
        total_tests = len(self.test_results)
        passed_tests = sum(1 for _, passed in self.test_results if passed)
        failed_tests = total_tests - passed_tests
        
        print(f"\n📊 Final Summary:")
        print(f"Total tests: {total_tests}")
        print(f"✅ Passed: {passed_tests}")
        print(f"❌ Failed: {failed_tests}")
        print(f"Success rate: {(passed_tests/total_tests*100):.1f}%")
        
        if failed_tests == 0:
            print("\n🎉 All tests passed successfully! Validation system is working correctly.")
        else:
            print(f"\n⚠️  Found {failed_tests} problems. Check results above.")
        
        return failed_tests == 0

async def main():
    """Main testing function."""
    print("🧪 Starting Validation System Safe Testing")
    print("=" * 60)
    print("💡 This script does NOT use real API keys")
    print("💡 No requests to external services are made")
    print("💡 Your limits are safe!")
    print("=" * 60)
    
    tester = ValidationTester()
    
    try:
        # Run all tests
        tester.test_configuration()
        tester.test_text_validation_basic()
        tester.test_voice_validation()
        tester.test_transcription_validation()
        await tester.test_message_validation()
        tester.test_rate_limiting()
        
        # Print summary
        success = tester.print_summary()
        
        return 0 if success else 1
        
    except Exception as e:
        print(f"\n💥 Critical error during testing: {e}")
        print("Check that all dependencies are installed and project is configured correctly.")
        return 2

if __name__ == "__main__":
    # Ensure real API keys are not used
    os.environ.pop("OPENAI_API_KEY", None)
    os.environ.pop("BOT_TOKEN", None)
    
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
