#!/usr/bin/env python3
"""
Interactive test script for manual validation system testing.
Allows entering text and checking how validation works.
Safe - does not use API keys and does not make real requests.
"""

import sys
import os
from pathlib import Path

# Add project root directory to PATH
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from app.services.validation_service import InputValidator, ValidationError
from app.config.settings import Settings

class InteractiveValidator:
    """Interactive validator for manual testing."""
    
    def __init__(self):
        self.validator = InputValidator()
        self.settings = Settings()
        
    def print_config(self):
        """Shows current validation settings."""
        print("⚙️  Current validation limits:")
        print(f"   📝 Text: {self.settings.TEXT_MIN_LENGTH}-{self.settings.TEXT_MAX_LENGTH} chars")
        print(f"   📝 Lines: max {self.settings.TEXT_MAX_LINES}")
        print(f"   🎤 Audio: {self.settings.VOICE_MIN_DURATION_SEC}-{self.settings.VOICE_MAX_DURATION_SEC} sec")
        print(f"   🎤 Size: max {self.settings.VOICE_MAX_SIZE_MB} MB")
        print(f"   ⏰ Limit: {self.settings.MAX_REQUESTS_PER_MINUTE}/min, {self.settings.MAX_REQUESTS_PER_HOUR}/hour")
        print()
    
    def test_text(self, text: str) -> bool:
        """Tests text validation."""
        try:
            result = self.validator.validate_text(text)
            print(f"✅ Text accepted: '{result[:50]}{'...' if len(result) > 50 else ''}'")
            print(f"   Length: {len(result)} chars")
            print(f"   Lines: {len(result.split(chr(10)))}")
            return True
        except ValidationError as e:
            print(f"❌ Text rejected: {e.message}")
            print(f"   Error code: {e.error_code}")
            return False
        except Exception as e:
            print(f"💥 Unexpected error: {e}")
            return False
    
    def test_voice_params(self, size_mb: float, duration_sec: float) -> bool:
        """Tests voice file parameters validation."""
        try:
            size_bytes = int(size_mb * 1024 * 1024)
            self.validator.validate_voice_file(size_bytes, duration_sec)
            print(f"✅ Voice file accepted: {size_mb}MB, {duration_sec}sec")
            return True
        except ValidationError as e:
            print(f"❌ Voice file rejected: {e.message}")
            print(f"   Error code: {e.error_code}")
            return False
        except Exception as e:
            print(f"💥 Unexpected error: {e}")
            return False
    
    def test_transcription(self, text: str) -> bool:
        """Tests transcribed text validation."""
        try:
            result = self.validator.validate_transcribed_text(text)
            print(f"✅ Transcription accepted: '{result[:50]}{'...' if len(result) > 50 else ''}'")
            return True
        except ValidationError as e:
            print(f"❌ Transcription rejected: {e.message}")
            print(f"   Error code: {e.error_code}")
            return False
        except Exception as e:
            print(f"💥 Unexpected error: {e}")
            return False
    
    def run_interactive(self):
        """Runs interactive mode."""
        print("🧪 Interactive Validation System Testing")
        print("=" * 55)
        print("💡 Safe - no API requests are made!")
        print("=" * 55)
        print()
        
        self.print_config()
        
        while True:
            print("Select test type:")
            print("1. 📝 Text validation test")
            print("2. 🎤 Voice file params test")  
            print("3. 📜 Transcription validation test")
            print("4. ⚙️  Show settings")
            print("5. 🚪 Exit")
            print()
            
            choice = input("Your choice (1-5): ").strip()
            print()
            
            if choice == "1":
                self.interactive_text_test()
            elif choice == "2":
                self.interactive_voice_test()
            elif choice == "3":
                self.interactive_transcription_test()
            elif choice == "4":
                self.print_config()
            elif choice == "5":
                print("👋 Goodbye!")
                break
            else:
                print("❌ Invalid choice. Try again.")
            
            print("-" * 55)
    
    def interactive_text_test(self):
        """Interactive text validation test."""
        print("📝 Text validation test")
        print("Enter text to check (or 'back' to return):")
        print()
        
        while True:
            text = input("Text: ")
            if text.lower() == "back":
                break
            
            print()
            self.test_text(text)
            print()
            print("Enter next text or 'back':")
    
    def interactive_voice_test(self):
        """Interactive voice file validation test."""
        print("🎤 Voice file params test")
        print("Enter file parameters (or 'back' to return):")
        print()
        
        while True:
            try:
                size_input = input("File size in MB: ")
                if size_input.lower() == "back":
                    break
                
                duration_input = input("Duration in seconds: ")
                if duration_input.lower() == "back":
                    break
                
                size_mb = float(size_input)
                duration_sec = float(duration_input)
                
                print()
                self.test_voice_params(size_mb, duration_sec)
                print()
                print("Enter next file parameters or 'back':")
                
            except ValueError:
                print("❌ Error: enter numeric values")
                print()
    
    def interactive_transcription_test(self):
        """Interactive transcription validation test."""
        print("📜 Transcription validation test")
        print("Enter transcription result (or 'back' to return):")
        print("💡 Spam checks are not applied for transcription")
        print()
        
        while True:
            text = input("Transcription: ")
            if text.lower() == "back":
                break
            
            print()
            self.test_transcription(text)
            print()
            print("Enter next transcription or 'back':")

def run_predefined_tests():
    """Runs a set of predefined tests."""
    print("🔬 Running predefined tests")
    print("=" * 40)
    
    validator = InteractiveValidator()
    
    test_cases = [
        # Text tests
        ("Normal text", "text", "Hello! How are you?"),
        ("Empty text", "text", ""),
        ("Very long text", "text", "A" * 5000),
        ("Many lines", "text", "\n".join(["line"] * 60)),
        ("Spam chars", "text", "a" * 60),
        ("Emoji", "text", "Hello! 😊 How are you? 🎉"),
        
        # Voice tests
        ("Normal voice", "voice", (1.5, 30.0)),  # 1.5MB, 30sec
        ("Big file", "voice", (30.0, 60.0)),     # 30MB, 60sec
        ("Long audio", "voice", (2.0, 400.0)),    # 2MB, 400sec
        ("Short audio", "voice", (0.1, 0.1)),     # 0.1MB, 0.1sec
        
        # Transcription
        ("Clean transcription", "transcription", "Welcome to our service"),
        ("Transcription with artifacts", "transcription", "umm... well... like..."),
        ("Empty transcription", "transcription", ""),
    ]
    
    passed = 0
    total = len(test_cases)
    
    for name, test_type, data in test_cases:
        print(f"\nTest: {name}")
        
        if test_type == "text":
            result = validator.test_text(data)
        elif test_type == "voice":
            size_mb, duration_sec = data
            result = validator.test_voice_params(size_mb, duration_sec)
        elif test_type == "transcription":
            result = validator.test_transcription(data)
        else:
            result = False
        
        if result:
            passed += 1
    
    print(f"\n📊 Results: {passed}/{total} tests passed")
    print(f"Success rate: {(passed/total*100):.1f}%")

def main():
    """Main function."""
    # Ensure not using real API keys
    os.environ.pop("OPENAI_API_KEY", None)
    os.environ.pop("BOT_TOKEN", None)
    
    print("Choose mode:")
    print("1. 🎮 Interactive testing")
    print("2. 🔬 Automatic tests")
    print()
    
    choice = input("Your choice (1-2): ").strip()
    print()
    
    if choice == "1":
        validator = InteractiveValidator()
        validator.run_interactive()
    elif choice == "2":
        run_predefined_tests()
    else:
        print("❌ Invalid choice")
        return 1
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
