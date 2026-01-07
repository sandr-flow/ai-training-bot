#!/usr/bin/env python3
"""
Diagnostic script for testing audio transcription.

Usage:
    python test_transcription.py
    
Examples with parameters:
    python test_transcription.py --file "path/to/file.ogg"
    python test_transcription.py --model "gpt-4o-transcribe"
    python test_transcription.py --language "en" --temperature 0.2
    python test_transcription.py --prompt "Conversation about work, machinery, excavator"
    
Available parameters:
    --file/-f       Path to audio file
    --model/-m      Model (whisper-1, gpt-4o-transcribe)
    --language/-l   Language (ru, en, etc. in ISO-639-1)
    --prompt/-p     Context prompt (up to 224 tokens)
    --temperature/-t Temperature 0.0-1.0 (0.0=deterministic, 1.0=creative)
"""

import asyncio
import argparse
import logging
import sys
from pathlib import Path
from io import BytesIO

# Add project root to PYTHONPATH
sys.path.insert(0, str(Path(__file__).parent.parent))

from openai import OpenAI
from app.config.settings import Settings

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)
logger = logging.getLogger(__name__)

# Default audio file path
DEFAULT_AUDIO_FILE = r"C:\Users\User\Downloads\audio_sample.ogg"  # Changed to generic path

# Default model (same as in bot)
DEFAULT_MODEL = "gpt-4o-transcribe"


async def transcribe_audio_file(
    file_path: str, 
    model: str = DEFAULT_MODEL,
    language: str = "ru",
    prompt: str = None,
    temperature: float = 0.9
) -> str:
    """
    Transcribes audio file via OpenAI API.
    
    Args:
        file_path: Path to audio file
        model: Model for transcription
        language: Audio language (ISO-639-1, e.g. "ru")
        prompt: Context prompt for model (up to 224 tokens)
        temperature: Sampling temperature (0.0-1.0, affects determinism)
        
    Returns:
        Transcribed text
    """
    try:
        # Check if file exists
        if not Path(file_path).exists():
            raise FileNotFoundError(f"File not found: {file_path}")
            
        # Read file to memory
        with open(file_path, "rb") as f:
            audio_data = f.read()
            
        logger.info(f"File loaded: {file_path} ({len(audio_data)} bytes)")
        
        # Create BytesIO object
        bytes_io = BytesIO(audio_data)
        
        # Get settings
        settings = Settings()
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY not set in .env file")
            
        # Create OpenAI client
        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        
        logger.info(f"Sending for transcription (model: {model})...")
        
        # Sync function to run in executor
        def _sync_transcribe():
            bytes_io.seek(0)
            # Determine file extension for MIME-type
            file_ext = Path(file_path).suffix.lower()
            mime_types = {
                '.ogg': 'audio/ogg',
                '.mp3': 'audio/mpeg',
                '.wav': 'audio/wav',
                '.m4a': 'audio/m4a',
                '.mp4': 'audio/mp4',
                '.webm': 'audio/webm'
            }
            mime_type = mime_types.get(file_ext, 'audio/ogg')
            
            # Form tuple for file transfer
            file_tuple = (f"audio{file_ext}", bytes_io, mime_type)
            
            # Form request parameters
            params = {
                "model": model,
                "file": file_tuple,
                "response_format": "text",
                "language": language,
                "temperature": temperature
            }
            
            # Add prompt if specified
            if prompt:
                params["prompt"] = prompt
                
            result = client.audio.transcriptions.create(**params)
            
            # Process result
            if isinstance(result, str):
                return result
            else:
                # If result is object, extract text
                text = getattr(result, "text", None)
                if not text and isinstance(result, dict):
                    text = result.get("text")
                return text or ""
        
        # Run in executor for async
        loop = asyncio.get_event_loop()
        transcribed_text = await loop.run_in_executor(None, _sync_transcribe)
        
        logger.info("Transcription completed successfully!")
        return transcribed_text.strip()
        
    except Exception as e:
        logger.error(f"Transcription error: {e} ({type(e).__name__})")
        return ""


async def main():
    """Main script function."""
    parser = argparse.ArgumentParser(
        description="Diagnostic script for testing audio transcription"
    )
    parser.add_argument(
        "--file", "-f",
        default=DEFAULT_AUDIO_FILE,
        help=f"Path to audio file (default: {DEFAULT_AUDIO_FILE})"
    )
    parser.add_argument(
        "--model", "-m",
        default=DEFAULT_MODEL,
        help=f"Model for transcription (default: {DEFAULT_MODEL})"
    )
    parser.add_argument(
        "--language", "-l",
        default="ru",
        help="Audio language in ISO-639-1 (default: ru)"
    )
    parser.add_argument(
        "--prompt", "-p",
        default=None,
        help="Context prompt for model (up to 224 tokens)"
    )
    parser.add_argument(
        "--temperature", "-t",
        type=float,
        default=0.0,
        help="Sampling temperature 0.0-1.0 (default: 0.0)"
    )
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("🎤 AUDIO TRANSCRIPTION DIAGNOSTICS")
    print("=" * 60)
    print(f"File: {args.file}")
    print(f"Model: {args.model}")
    print(f"Language: {args.language}")
    print(f"Temperature: {args.temperature}")
    if args.prompt:
        print(f"Prompt: {args.prompt}")
    print("-" * 60)
    
    # Run transcription
    result = await transcribe_audio_file(
        args.file, 
        args.model, 
        args.language, 
        args.prompt, 
        args.temperature
    )
    
    print("\n📝 TRANSCRIPTION RESULT:")
    print("-" * 60)
    if result:
        print(f'"{result}"')
        print(f"\nText length: {len(result)} chars")
    else:
        print("❌ Transcription failed or returned empty result")
    
    print("=" * 60)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⚠️ Interrupted by user")
    except Exception as e:
        print(f"\n❌ Critical error: {e}")
        sys.exit(1)
