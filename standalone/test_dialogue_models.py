"""
Script for testing dialogue models outside the bot interface.

Allows:
- Selecting a case (career_dialog, fb_employee, fb_peer)
- Testing the dialogue model (DIALOGUE_MODEL)
- Testing the reviewer (REVIEWER_MODEL)
- Logging all model inputs and outputs

Usage:
    python standalone/test_dialogue_models.py
"""

import asyncio
import json
import logging
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.config.settings import Settings
from app.services.ai_service import initialize_ai_providers, get_ai_gateway
from app.providers.base import ProviderType

# Import case configs
from app.cases.career_dialog.config import CareerDialogConfig, DIALOGUE_MODEL as CAREER_DIALOGUE_MODEL, REVIEWER_MODEL as CAREER_REVIEWER_MODEL
from app.cases.fb_employee.config import AIDemoConfig, DIALOGUE_MODEL as FB_EMPLOYEE_DIALOGUE_MODEL, REVIEWER_MODEL as FB_EMPLOYEE_REVIEWER_MODEL
from app.cases.fb_peer.config import FBPeerConfig, DIALOGUE_MODEL as FB_PEER_DIALOGUE_MODEL, REVIEWER_MODEL as FB_PEER_REVIEWER_MODEL

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


class DialogueTester:
    """Class for testing dialogue models."""
    
    def __init__(self, case_id: str):
        """
        Initializes tester for a specific case.
        
        Args:
            case_id: Case identifier (career_dialog, fb_employee, fb_peer)
        """
        self.case_id = case_id
        self.config = self._get_config()
        self.dialogue_model = self._get_dialogue_model()
        self.reviewer_model = self._get_reviewer_model()
        self.dialogue_entries = []
        self.turn_count = 0
        self.components_achieved = set()
        self.ai_gateway = get_ai_gateway()
        
        # Log to file
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_file = project_root / "standalone" / f"dialogue_test_{case_id}_{timestamp}.log"
        self.log_file.parent.mkdir(exist_ok=True)
        
    def _get_config(self):
        """Returns configuration for selected case."""
        configs = {
            "career_dialog": CareerDialogConfig,
            "fb_employee": AIDemoConfig,
            "fb_peer": FBPeerConfig,
        }
        if self.case_id not in configs:
            raise ValueError(f"Unknown case: {self.case_id}. Available: {list(configs.keys())}")
        return configs[self.case_id]
    
    def _get_dialogue_model(self) -> str:
        """Returns model for dialogue."""
        models = {
            "career_dialog": CAREER_DIALOGUE_MODEL,
            "fb_employee": FB_EMPLOYEE_DIALOGUE_MODEL,
            "fb_peer": FB_PEER_DIALOGUE_MODEL,
        }
        return models[self.case_id]
    
    def _get_reviewer_model(self) -> str:
        """Returns model for reviewer."""
        models = {
            "career_dialog": CAREER_REVIEWER_MODEL,
            "fb_employee": FB_EMPLOYEE_REVIEWER_MODEL,
            "fb_peer": FB_PEER_REVIEWER_MODEL,
        }
        return models[self.case_id]
    
    def _log(self, message: str):
        """Logs message to file and console."""
        logger.info(message)
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().isoformat()} | {message}\n")
    
    def _log_separator(self, title: str = ""):
        """Logs a separator."""
        separator = "=" * 80
        if title:
            self._log(f"\n{separator}")
            self._log(f"  {title}")
            self._log(separator)
        else:
            self._log(separator)
    
    def _parse_ai_response(self, response_text: str) -> dict:
        """Parses JSON response from AI with fallback."""
        try:
            start_idx = response_text.find('{')
            end_idx = response_text.rfind('}') + 1
            
            if start_idx != -1 and end_idx > start_idx:
                json_str = response_text[start_idx:end_idx]
                parsed = json.loads(json_str)
                
                if "ReplyText" in parsed:
                    return parsed
                    
        except (json.JSONDecodeError, ValueError) as e:
            self._log(f"⚠️  JSON parse error: {e}")
        
        # Fallback
        if self.case_id == "career_dialog":
            return {
                "ReplyText": response_text,
                "Aspirations": False,
                "Strengths": False,
                "Development": False,
                "Opportunities": False,
                "Plan": False
            }
        else:  # fb_employee or fb_peer
            return {
                "ReplyText": response_text,
                "Behavior": False,
                "Result": False,
                "Emotion": False,
                "Question": False,
                "Agreement": False
            }
    
    def _parse_reviewer_response(self, response_text: str) -> dict:
        """Parses JSON response from reviewer."""
        try:
            start_idx = response_text.find('{')
            end_idx = response_text.rfind('}') + 1
            
            if start_idx != -1 and end_idx > start_idx:
                json_str = response_text[start_idx:end_idx]
                parsed = json.loads(json_str)
                
                if "overall" in parsed:
                    return parsed
                    
        except (json.JSONDecodeError, ValueError) as e:
            self._log(f"⚠️  Reviewer JSON parse error: {e}")
        
        return {
            "overall": response_text,
            "goodPoints": [],
            "improvementPoints": []
        }
    
    def _extract_dialogue_text(self) -> str:
        """Extracts dialogue only for reviewer."""
        dialogue_lines = []
        for entry in self.dialogue_entries:
            role = entry.get("role", "")
            text = entry.get("text", "")
            if role and text:
                dialogue_lines.append(f"{role}: {text}")
        return "\n\n".join(dialogue_lines)
    
    async def send_user_message(self, user_text: str) -> dict:
        """
        Sends user message to model and returns response.
        
        Args:
            user_text: User message text
            
        Returns:
            dict: Dictionary with results (parsed_response, raw_response, etc.)
        """
        self.turn_count += 1
        
        self._log_separator(f"TURN #{self.turn_count}")
        
        # Format prompt
        user_prompt = self.config.get_user_prompt(user_text)
        system_prompt = self.config.SYSTEM_PROMPT
        
        # Log input data
        self._log("\n📥 INPUT DATA:")
        self._log(f"   Model: {self.dialogue_model}")
        self._log(f"   User ID: 999999 (test)")
        self._log(f"\n📝 USER MESSAGE (original):")
        self._log(f"   {user_text}")
        self._log(f"\n📝 USER PROMPT (sent to model):")
        self._log(f"   {user_prompt}")
        self._log(f"\n📝 SYSTEM PROMPT:")
        for line in system_prompt.split('\n')[:10]:  # First 10 lines
            self._log(f"   {line}")
        self._log(f"   ... (total {len(system_prompt)} chars)")
        
        # Send request
        self._log("\n⏳ Sending request to AI...")
        response = await self.ai_gateway.send_message(
            user_id=999999,  # Test ID
            message=user_prompt,
            system_prompt=system_prompt,
            provider_type=ProviderType.OPENAI,
            model_override=self.dialogue_model,
        )
        
        # Log raw response
        self._log("\n📤 MODEL RESPONSE (RAW):")
        if not response.success:
            self._log(f"   ❌ ERROR: {response.error}")
            return {
                "success": False,
                "error": response.error,
                "turn": self.turn_count
            }
        
        raw_content = response.content or "(empty response)"
        self._log(f"   {raw_content}")
        
        # Parse JSON
        parsed_response = self._parse_ai_response(raw_content)
        
        self._log("\n📊 PARSED RESPONSE:")
        self._log(f"   ReplyText: {parsed_response.get('ReplyText', 'N/A')}")
        
        # Log component flags
        self._log("\n🎯 COMPONENT FLAGS:")
        if self.case_id == "career_dialog":
            components = ["Aspirations", "Strengths", "Development", "Opportunities", "Plan"]
            labels = self.config.CAREER_LABELS
        else:
            components = ["Behavior", "Result", "Emotion", "Question", "Agreement"]
            labels = self.config.PROVD_LABELS
        
        for key in components:
            value = parsed_response.get(key, False)
            status = "✅" if value else "❌"
            label = labels.get(key, key)
            self._log(f"   {status} {label}: {value}")
            
            # Update achieved components
            if value:
                self.components_achieved.add(key)
        
        # Save to dialogue history
        if self.case_id == "career_dialog":
            user_role = "Manager"
            ai_role = "Maxim"
        elif self.case_id == "fb_employee":
            user_role = "Manager"
            ai_role = "Evgeny"
        else:  # fb_peer
            user_role = "Colleague"
            ai_role = "Alexander"
        
        self.dialogue_entries.append({"role": user_role, "text": user_text})
        self.dialogue_entries.append({"role": ai_role, "text": parsed_response.get("ReplyText", "")})
        
        # Progress status
        self._log(f"\n📈 PROGRESS:")
        self._log(f"   Turn: {self.turn_count}/{self.config.MAX_DIALOGUE_TURNS}")
        self._log(f"   Components: {len(self.components_achieved)}/5")
        self._log(f"   Achieved: {', '.join(sorted(self.components_achieved))}")
        
        return {
            "success": True,
            "turn": self.turn_count,
            "raw_response": raw_content,
            "parsed_response": parsed_response,
            "user_prompt": user_prompt,
            "system_prompt": system_prompt,
            "components_achieved": self.components_achieved.copy(),
            "all_components_achieved": len(self.components_achieved) >= 5,
            "max_turns_reached": self.turn_count >= self.config.MAX_DIALOGUE_TURNS
        }
    
    async def request_review(self) -> dict:
        """
        Requests dialogue analysis from reviewer.
        
        Returns:
            dict: Dictionary with review results
        """
        self._log_separator("REVIEW REQUEST")
        
        # Extract dialogue
        dialogue_text = self._extract_dialogue_text()
        
        if not dialogue_text.strip():
            self._log("❌ Dialogue is empty, review impossible")
            return {
                "success": False,
                "error": "Dialogue too short"
            }
        
        # Format reviewer prompt
        reviewer_prompt = self.config.get_reviewer_prompt(dialogue_text)
        reviewer_system_prompt = self.config.REVIEWER_SYSTEM_PROMPT
        
        # Log reviewer input data
        self._log("\n📥 REVIEWER INPUT DATA:")
        self._log(f"   Model: {self.reviewer_model}")
        self._log(f"   User ID: 1999999 (test reviewer)")
        
        self._log(f"\n📝 DIALOGUE FOR ANALYSIS:")
        for line in dialogue_text.split('\n')[:20]:  # First 20 lines
            self._log(f"   {line}")
        if len(dialogue_text.split('\n')) > 20:
            self._log(f"   ... (total {len(dialogue_text.split(chr(10)))} lines)")
        
        self._log(f"\n📝 REVIEWER PROMPT:")
        for line in reviewer_prompt.split('\n')[:15]:
            self._log(f"   {line}")
        self._log(f"   ... (total {len(reviewer_prompt)} chars)")
        
        self._log(f"\n📝 REVIEWER SYSTEM PROMPT:")
        for line in reviewer_system_prompt.split('\n')[:10]:
            self._log(f"   {line}")
        self._log(f"   ... (total {len(reviewer_system_prompt)} chars)")
        
        # Clear reviewer context
        self.ai_gateway.clear_conversation(1999999)
        
        # Send request
        self._log("\n⏳ Sending request to reviewer...")
        response = await self.ai_gateway.send_message(
            user_id=1999999,
            message=reviewer_prompt,
            system_prompt=reviewer_system_prompt,
            provider_type=ProviderType.OPENAI,
            model_override=self.reviewer_model
        )
        
        # Log reviewer response
        self._log("\n📤 REVIEWER RESPONSE (RAW):")
        if not response.success:
            self._log(f"   ❌ ERROR: {response.error}")
            return {
                "success": False,
                "error": response.error
            }
        
        raw_content = response.content or "(empty response)"
        self._log(f"   {raw_content}")
        
        # Parse reviewer response
        parsed_review = self._parse_reviewer_response(raw_content)
        
        self._log("\n📊 PARSED ANALYSIS:")
        self._log(f"   Overall: {parsed_review.get('overall', 'N/A')}")
        
        good_points = parsed_review.get("goodPoints", [])
        if good_points:
            self._log(f"\n   ✅ What went well:")
            for i, point in enumerate(good_points, 1):
                self._log(f"      {i}. {point}")
        
        improvement_points = parsed_review.get("improvementPoints", [])
        if improvement_points:
            self._log(f"\n   💡 What could be improved:")
            for i, point in enumerate(improvement_points, 1):
                self._log(f"      {i}. {point}")
        
        return {
            "success": True,
            "raw_response": raw_content,
            "parsed_review": parsed_review,
            "reviewer_prompt": reviewer_prompt,
            "dialogue_text": dialogue_text
        }
    
    def print_summary(self):
        """Prints final summary of the dialogue."""
        self._log_separator("FINAL SUMMARY")
        self._log(f"📊 Case: {self.case_id}")
        self._log(f"📊 Total turns: {self.turn_count}")
        self._log(f"📊 Components achieved: {len(self.components_achieved)}/5")
        self._log(f"📊 Component list: {', '.join(sorted(self.components_achieved)) if self.components_achieved else 'none'}")
        self._log(f"📊 Log file: {self.log_file}")
        self._log_separator()


async def interactive_test(case_id: str):
    """
    Runs interactive testing of dialogue model.
    
    Args:
        case_id: Case identifier
    """
    print("\n" + "=" * 80)
    print(f"🧪 DIALOGUE MODEL TESTING: {case_id.upper()}")
    print("=" * 80)
    
    tester = DialogueTester(case_id)
    
    # Show case info
    print(f"\n📋 Case Configuration:")
    print(f"   Case ID: {tester.case_id}")
    print(f"   Dialogue Model: {tester.dialogue_model}")
    print(f"   Reviewer Model: {tester.reviewer_model}")
    print(f"   Max Turns: {tester.config.MAX_DIALOGUE_TURNS}")
    print(f"   Log file: {tester.log_file}")
    
    print(f"\n📝 Case Start Message:")
    print(tester.config.get_start_message())
    
    print("\n" + "-" * 80)
    print("💬 DIALOGUE START")
    print("-" * 80)
    print("\nEnter reply (or commands: 'review' - get analysis, 'quit' - exit):\n")
    
    while True:
        try:
            # Get user input
            user_input = input(f"Turn {tester.turn_count + 1}> ").strip()
            
            if not user_input:
                continue
            
            # Handle commands
            if user_input.lower() in ['quit', 'exit', 'q']:
                print("\n👋 Exiting test...")
                break
            
            if user_input.lower() in ['review', 'r']:
                print("\n🔍 Requesting dialogue analysis...")
                result = await tester.request_review()
                
                if result["success"]:
                    parsed_review = result["parsed_review"]
                    print(f"\n📊 REVIEWER ANALYSIS:")
                    print(f"\n{parsed_review.get('overall', 'N/A')}")
                    
                    good_points = parsed_review.get("goodPoints", [])
                    if good_points:
                        print(f"\n✅ What went well:")
                        for i, point in enumerate(good_points, 1):
                            print(f"   {i}. {point}")
                    
                    improvement_points = parsed_review.get("improvementPoints", [])
                    if improvement_points:
                        print(f"\n💡 What could be improved:")
                        for i, point in enumerate(improvement_points, 1):
                            print(f"   {i}. {point}")
                else:
                    print(f"\n❌ Error: {result.get('error', 'Unknown error')}")
                
                print("\n" + "-" * 80)
                continue
            
            # Send message
            result = await tester.send_user_message(user_input)
            
            if not result["success"]:
                print(f"\n❌ Error: {result.get('error', 'Unknown error')}")
                continue
            
            # Show model response
            parsed = result["parsed_response"]
            reply_text = parsed.get("ReplyText", "")
            
            # Determine character name
            if case_id == "career_dialog":
                character_name = "Maxim"
            elif case_id == "fb_employee":
                character_name = "Evgeny"
            else:
                character_name = "Alexander"
            
            print(f"\n{character_name}: {reply_text}")
            
            # Show flags (if any True)
            if case_id == "career_dialog":
                components = ["Aspirations", "Strengths", "Development", "Opportunities", "Plan"]
            else:
                components = ["Behavior", "Result", "Emotion", "Question", "Agreement"]
            
            detected = [k for k in components if parsed.get(k, False)]
            if detected:
                print(f"   [Detected: {', '.join(detected)}]")
            
            # Show progress
            print(f"   📊 Progress: {len(result['components_achieved'])}/5 components, turn {result['turn']}/{tester.config.MAX_DIALOGUE_TURNS}")
            
            # Check completion conditions
            if result["all_components_achieved"]:
                print("\n✅ All components achieved!")
                
                auto_review = input("\n🔍 Request analysis automatically? (y/n): ").strip().lower()
                if auto_review == 'y':
                    result = await tester.request_review()
                    if result["success"]:
                        parsed_review = result["parsed_review"]
                        print(f"\n📊 REVIEWER ANALYSIS:")
                        print(f"\n{parsed_review.get('overall', 'N/A')}")
                        
                        good_points = parsed_review.get("goodPoints", [])
                        if good_points:
                            print(f"\n✅ What went well:")
                            for i, point in enumerate(good_points, 1):
                                print(f"   {i}. {point}")
                        
                        improvement_points = parsed_review.get("improvementPoints", [])
                        if improvement_points:
                            print(f"\n💡 What could be improved:")
                            for i, point in enumerate(improvement_points, 1):
                                print(f"   {i}. {point}")
                break
            
            if result["max_turns_reached"]:
                print(f"\n⏱️ Turn limit reached ({tester.config.MAX_DIALOGUE_TURNS})")
                
                auto_review = input("\n🔍 Request analysis automatically? (y/n): ").strip().lower()
                if auto_review == 'y':
                    result = await tester.request_review()
                    if result["success"]:
                        parsed_review = result["parsed_review"]
                        print(f"\n📊 REVIEWER ANALYSIS:")
                        print(f"\n{parsed_review.get('overall', 'N/A')}")
                        
                        good_points = parsed_review.get("goodPoints", [])
                        if good_points:
                            print(f"\n✅ What went well:")
                            for i, point in enumerate(good_points, 1):
                                print(f"   {i}. {point}")
                        
                        improvement_points = parsed_review.get("improvementPoints", [])
                        if improvement_points:
                            print(f"\n💡 What could be improved:")
                            for i, point in enumerate(improvement_points, 1):
                                print(f"   {i}. {point}")
                break
            
            print()  # Empty line for readability
            
        except KeyboardInterrupt:
            print("\n\n⚠️  Interrupted by user")
            break
        except Exception as e:
            print(f"\n❌ Unexpected error: {e}")
            logger.exception("Error in interactive testing")
            break
    
    # Final summary
    print("\n" + "=" * 80)
    tester.print_summary()
    print("\n✅ All logs saved to file: " + str(tester.log_file))


async def main():
    """Main function."""
    print("\n" + "=" * 80)
    print("🧪 DIALOGUE MODEL TESTING")
    print("=" * 80)
    
    # Initialize AI providers
    print("\n⏳ Initializing AI providers...")
    try:
        initialize_ai_providers()
        ai_gateway = get_ai_gateway()
        available = ai_gateway.get_available_providers()
        
        if not available:
            print("❌ AI providers unavailable. Check configuration (OPENAI_API_KEY in .env)")
            return
        
        print(f"✅ Initialized providers: {[p.value for p in available]}")
    except Exception as e:
        print(f"❌ Initialization error: {e}")
        logger.exception("AI providers initialization error")
        return
    
    # Select case
    print("\n📋 Available cases:")
    print("   1. career_dialog - Career Dialog")
    print("   2. fb_employee - Employee Feedback (PROVD)")
    print("   3. fb_peer - Peer Feedback (PROVD)")
    
    while True:
        choice = input("\nSelect case (1-3) or 'q' to exit: ").strip()
        
        if choice.lower() in ['q', 'quit', 'exit']:
            print("👋 Goodbye!")
            return
        
        case_map = {
            "1": "career_dialog",
            "2": "fb_employee",
            "3": "fb_peer"
        }
        
        if choice in case_map:
            case_id = case_map[choice]
            await interactive_test(case_id)
            
            # Ask if continue
            again = input("\n🔄 Test another case? (y/n): ").strip().lower()
            if again != 'y':
                print("👋 Goodbye!")
                break
        else:
            print("❌ Invalid choice. Try again.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⚠️  Program interrupted by user")
    except Exception as e:
        print(f"\n❌ Critical error: {e}")
        logger.exception("Critical error")
