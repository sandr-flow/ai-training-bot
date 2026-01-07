#!/usr/bin/env python3
"""
Standalone test script for checking validation logic.
Does NOT require project dependencies.
Safe - does not use API keys and does not make external requests.
"""

import re
import sys
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Optional


class ValidationError(Exception):
    """Validation exception with user-friendly message."""
    def __init__(self, message: str, error_code: str = "VALIDATION_ERROR"):
        self.message = message
        self.error_code = error_code
        super().__init__(message)


class MockSettings:
    """Mock settings for testing."""
    TEXT_MAX_LENGTH = 4000
    TEXT_MAX_LINES = 50
    TEXT_MIN_LENGTH = 1
    VOICE_MAX_SIZE_MB = 25.0
    VOICE_MAX_DURATION_SEC = 300
    VOICE_MIN_DURATION_SEC = 0.5
    MAX_REQUESTS_PER_MINUTE = 20
    MAX_REQUESTS_PER_HOUR = 100


class RateLimiter:
    """Simple rate limiter to limit request frequency."""
    
    def __init__(self):
        self.requests = defaultdict(list)  # user_id -> [timestamps]
    
    def check_rate_limit(self, user_id: int, max_per_minute: int, max_per_hour: int) -> Optional[int]:
        """
        Checks request limits. Returns None if OK, otherwise seconds until unlock.
        """
        now = datetime.now()
        user_requests = self.requests[user_id]
        
        # Clear old requests (older than hour)
        hour_ago = now - timedelta(hours=1)
        user_requests[:] = [req_time for req_time in user_requests if req_time > hour_ago]
        
        # Check hour limit
        if len(user_requests) >= max_per_hour:
            return 3600  # Wait an hour
        
        # Check minute limit
        minute_ago = now - timedelta(minutes=1)
        recent_requests = [req_time for req_time in user_requests if req_time > minute_ago]
        
        if len(recent_requests) >= max_per_minute:
            return 60  # Wait a minute
        
        # Add current request
        user_requests.append(now)
        return None


class StandaloneValidator:
    """Standalone validator for testing."""
    
    # Patterns for detecting spam/invalid content
    FORBIDDEN_PATTERNS = [
        r'(.)\1{50,}',                    # 50+ repeated characters in a row
        r'[^\w\s\.\,\!\?\-\:\;\(\)]{20,}', # 20+ special characters in a row
        r'^[\s\n\r\t]*$',                # whitespace only
    ]
    
    # User-friendly error messages (translated to English, though original code had Russian messages, assumed target is English)
    # Update: Keeping messages in English as per task requirement.
    ERROR_MESSAGES = {
        "TEXT_TOO_LONG": "📝 Message too long (max {limit} chars). Please shorten it.",
        "TEXT_TOO_SHORT": "📝 Message too short. Write something meaningful.",
        "TEXT_TOO_MANY_LINES": "📝 Too many lines (max {limit}). Structure message more compactly.",
        "TEXT_EMPTY": "📝 Empty message. Write something.",
        "VOICE_TOO_LARGE": "🎤 Audio file too large (max {limit}MB). Record shorter one.",
        "VOICE_TOO_LONG": "🎤 Audio too long (max {limit} sec). Record shorter one.",
        "VOICE_TOO_SHORT": "🎤 Audio too short. Speak a bit longer.",
        "CONTENT_SPAM": "🚫 Spam or invalid content detected. Write a meaningful message.",
        "RATE_LIMIT": "⏰ Too many requests. Wait {seconds} seconds.",
        "TRANSCRIPTION_EMPTY": "🎤 Could not recognize speech. Try recording again or write as text.",
    }
    
    def __init__(self):
        self.settings = MockSettings()
        self.rate_limiter = RateLimiter()
        self._compile_patterns()
    
    def _compile_patterns(self):
        """Compile regex patterns for performance."""
        self.compiled_patterns = [re.compile(pattern) for pattern in self.FORBIDDEN_PATTERNS]
    
    def _check_rate_limit(self, user_id: int) -> None:
        """Checks rate limit and raises exception if exceeded."""
        wait_seconds = self.rate_limiter.check_rate_limit(
            user_id, 
            self.settings.MAX_REQUESTS_PER_MINUTE,
            self.settings.MAX_REQUESTS_PER_HOUR
        )
        
        if wait_seconds:
            raise ValidationError(
                self.ERROR_MESSAGES["RATE_LIMIT"].format(seconds=wait_seconds),
                "RATE_LIMIT"
            )
    
    def _check_forbidden_patterns(self, text: str) -> None:
        """Checks text for spam patterns."""
        for pattern in self.compiled_patterns:
            if pattern.search(text):
                raise ValidationError(
                    self.ERROR_MESSAGES["CONTENT_SPAM"],
                    "CONTENT_SPAM"
                )
    
    def validate_text(self, text: str, check_patterns: bool = True) -> str:
        """Text input validation. Returns cleaned text."""
        if not text:
            raise ValidationError(
                self.ERROR_MESSAGES["TEXT_EMPTY"],
                "TEXT_EMPTY"
            )
        
        # Remove extra whitespace around
        cleaned_text = text.strip()
        
        if not cleaned_text:
            raise ValidationError(
                self.ERROR_MESSAGES["TEXT_EMPTY"],
                "TEXT_EMPTY"
            )
        
        # Check length
        if len(cleaned_text) < self.settings.TEXT_MIN_LENGTH:
            raise ValidationError(
                self.ERROR_MESSAGES["TEXT_TOO_SHORT"],
                "TEXT_TOO_SHORT"
            )
        
        if len(cleaned_text) > self.settings.TEXT_MAX_LENGTH:
            raise ValidationError(
                self.ERROR_MESSAGES["TEXT_TOO_LONG"].format(limit=self.settings.TEXT_MAX_LENGTH),
                "TEXT_TOO_LONG"
            )
        
        # Check line count
        line_count = len(cleaned_text.split('\n'))
        if line_count > self.settings.TEXT_MAX_LINES:
            raise ValidationError(
                self.ERROR_MESSAGES["TEXT_TOO_MANY_LINES"].format(limit=self.settings.TEXT_MAX_LINES),
                "TEXT_TOO_MANY_LINES"
            )
        
        # Check for spam patterns
        if check_patterns:
            self._check_forbidden_patterns(cleaned_text)
        
        return cleaned_text
    
    def validate_voice_file(self, file_size: int, duration: float) -> None:
        """Voice file validation."""
        # Check file size
        size_mb = file_size / (1024 * 1024)
        if size_mb > self.settings.VOICE_MAX_SIZE_MB:
            raise ValidationError(
                self.ERROR_MESSAGES["VOICE_TOO_LARGE"].format(limit=self.settings.VOICE_MAX_SIZE_MB),
                "VOICE_TOO_LARGE"
            )
        
        # Check duration
        if duration > self.settings.VOICE_MAX_DURATION_SEC:
            raise ValidationError(
                self.ERROR_MESSAGES["VOICE_TOO_LONG"].format(limit=self.settings.VOICE_MAX_DURATION_SEC),
                "VOICE_TOO_LONG"
            )
        
        if duration < self.settings.VOICE_MIN_DURATION_SEC:
            raise ValidationError(
                self.ERROR_MESSAGES["VOICE_TOO_SHORT"],
                "VOICE_TOO_SHORT"
            )
    
    def validate_transcribed_text(self, text: str) -> str:
        """Transcribed text validation."""
        if not text or not text.strip():
            raise ValidationError(
                self.ERROR_MESSAGES["TRANSCRIPTION_EMPTY"],
                "TRANSCRIPTION_EMPTY"
            )
        
        # Apply standard text validation, but without spam check
        return self.validate_text(text, check_patterns=False)


class ValidationTester:
    """Class for validation testing."""
    
    def __init__(self):
        self.validator = StandaloneValidator()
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
        print("\n🔤 Testing text validation:")
        
        test_cases = [
            ("Normal text", "Hello! How are you?", True),
            ("Empty text", "", False),
            ("Spaces only", "   ", False),
            ("Too long text", "A" * 5000, False),
            ("Many lines", "\n".join(["line"] * 60), False),
            ("Spam chars", "a" * 60, False),
            ("Emoji text", "Hello! 😊 How are you?", True),
            ("Text with numbers", "I have 5 apples and 3 oranges", True),
        ]
        
        for name, text, should_pass in test_cases:
            try:
                result = self.validator.validate_text(text)
                if should_pass:
                    self.log_test(name, True, f"Result: '{result[:30]}{'...' if len(result) > 30 else ''}'")
                else:
                    self.log_test(name, False, "Should have been an error")
            except ValidationError as e:
                if not should_pass:
                    self.log_test(name, True, f"Correctly rejected: {e.message[:60]}...")
                else:
                    self.log_test(name, False, f"Unexpected error: {e.message}")
            except Exception as e:
                self.log_test(name, False, f"Critical error: {e}")
    
    def test_voice_validation(self):
        """Test voice messages validation."""
        print("\n🎤 Testing voice message validation:")
        
        test_cases = [
            ("Normal file", 1024 * 1024, 30.0, True),  # 1MB, 30 sec
            ("Small file", 1024, 1.0, True),  # 1KB, 1 sec
            ("Big file", int(30 * 1024 * 1024), 60.0, False),  # 30MB, 60 sec
            ("Long audio", 1024 * 1024, 400.0, False),  # 1MB, 400 sec
            ("Short audio", 1024, 0.1, False),  # 1KB, 0.1 sec
            ("Borderline size", int(25 * 1024 * 1024), 60.0, True),  # exactly 25MB
            ("Borderline duration", 1024, 300.0, True),  # exactly 300 sec
        ]
        
        for name, size, duration, should_pass in test_cases:
            try:
                self.validator.validate_voice_file(size, duration)
                if should_pass:
                    self.log_test(name, True, f"{size/(1024*1024):.1f}MB, {duration}sec")
                else:
                    self.log_test(name, False, "Should have been an error")
            except ValidationError as e:
                if not should_pass:
                    self.log_test(name, True, f"Correctly rejected: {e.message[:60]}...")
                else:
                    self.log_test(name, False, f"Unexpected error: {e.message}")
            except Exception as e:
                self.log_test(name, False, f"Critical error: {e}")
    
    def test_transcription_validation(self):
        """Test transcribed text validation."""
        print("\n📝 Testing transcription validation:")
        
        test_cases = [
            ("Clean transcription", "Hello, how are you?", True),
            ("Transcription with artifacts", "umm... well... like...", True),
            ("Empty transcription", "", False),
            ("Spaces only", "   ", False),
            ("Long transcription", "A" * 5000, False),
            ("Many lines", "\n".join(["word"] * 60), False),
        ]
        
        for name, text, should_pass in test_cases:
            try:
                result = self.validator.validate_transcribed_text(text)
                if should_pass:
                    self.log_test(name, True, f"Result: '{result[:30]}{'...' if len(result) > 30 else ''}'")
                else:
                    self.log_test(name, False, "Should have been an error")
            except ValidationError as e:
                if not should_pass:
                    self.log_test(name, True, f"Correctly rejected: {e.message[:60]}...")
                else:
                    self.log_test(name, False, f"Unexpected error: {e.message}")
            except Exception as e:
                self.log_test(name, False, f"Critical error: {e}")
    
    def test_rate_limiting(self):
        """Test rate limiting."""
        print("\n⏰ Testing rate limiting:")
        
        user_id = 99999  # test ID
        
        # Test: many fast requests from one user
        rate_limited = False
        requests_made = 0
        try:
            for i in range(self.validator.settings.MAX_REQUESTS_PER_MINUTE + 5):
                self.validator._check_rate_limit(user_id)
                requests_made = i + 1
        except ValidationError as e:
            rate_limited = True
            self.log_test("Rate limiting per minute", True, 
                         f"Blocked after {requests_made} requests: {e.message[:50]}...")
        
        if not rate_limited:
            self.log_test("Rate limiting per minute", False, 
                         f"Rate limit did not trigger after {requests_made} requests")
    
    def test_edge_cases(self):
        """Test edge cases."""
        print("\n🔍 Testing edge cases:")
        
        # Edge cases for text length
        try:
            # Minimal length
            result = self.validator.validate_text("a")
            self.log_test("Minimal text length", True, "1 char accepted")
        except Exception as e:
            self.log_test("Minimal text length", False, str(e))
        
        try:
            # Maximum length (but not spam)
            max_text = ("This is a sentence. " * 250)[:self.validator.settings.TEXT_MAX_LENGTH]
            result = self.validator.validate_text(max_text)
            self.log_test("Maximum text length", True, f"{len(result)} chars accepted")
        except Exception as e:
            self.log_test("Maximum text length", False, str(e))
        
        # Edge cases for voice
        try:
            # Minimal duration
            self.validator.validate_voice_file(1024, self.validator.settings.VOICE_MIN_DURATION_SEC)
            self.log_test("Minimal voice duration", True, "0.5 sec accepted")
        except Exception as e:
            self.log_test("Minimal voice duration", False, str(e))
    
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
            print("\n🎉 All tests passed successfully! Validation logic works correctly.")
        else:
            print(f"\n⚠️  Found {failed_tests} problems. Check results above.")
        
        return failed_tests == 0


def main():
    """Main testing function."""
    print("🧪 Standalone Validation Logic Testing")
    print("=" * 50)
    print("💡 This script does NOT require project dependencies")
    print("💡 NO external requests are made")
    print("💡 Your limits are safe!")
    print("=" * 50)
    
    tester = ValidationTester()
    
    try:
        # Run all tests
        tester.test_text_validation_basic()
        tester.test_voice_validation()
        tester.test_transcription_validation()
        tester.test_rate_limiting()
        tester.test_edge_cases()
        
        # Print summary
        success = tester.print_summary()
        
        return 0 if success else 1
        
    except Exception as e:
        print(f"\n💥 Critical error during testing: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
