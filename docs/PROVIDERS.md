# AI Providers

## OpenAI

**Configuration:**
```
OPENAI_API_KEY=sk-...
```

**Models:**
- gpt-5 — reviewer
- gpt-5-mini — dialogues

**Audio:**
- Formats: MP3, MP4, MPEG, MPGA, M4A, OGG, FLAC, WAV, WEBM
- Max size: 25 MB
- Transcription: gpt-4o-transcribe

---

## Google Gemini

**Configuration:**
```
GEMINI_API_KEY=your-google-api-key
```
Get key: https://aistudio.google.com/apikey

**Models:**
- gemini-2.5-flash 

**Audio:**
- Formats: audio/wav, audio/mp3, audio/aac, audio/ogg, audio/flac
- Max size: 20 MB
- Max duration: 15 minutes
- Built-in speech recognition

---

## Code Usage

**OpenAI:**
```python
from app.providers.base import ProviderType

response = await ai_gateway.send_message(
    user_id=user_id,
    message=message,
    system_prompt=system_prompt,
    provider_type=ProviderType.OPENAI,
    model_override="gpt-5-mini"
)
```

**Gemini:**
```python
response = await ai_gateway.send_message(
    user_id=user_id,
    message=message,
    system_prompt=system_prompt,
    provider_type=ProviderType.GEMINI,
    model_override="gemini-2.0-flash"
)
```

**Gemini with audio:**
```python
from io import BytesIO

file = await message.bot.get_file(message.voice.file_id)
buffer = BytesIO()
await message.bot.download(file, buffer)

response = await ai_gateway.send_message(
    user_id=user_id,
    message="Transcribe this audio",
    system_prompt=system_prompt,
    provider_type=ProviderType.GEMINI,
    audio_bytes=buffer
)
```

---

## Dependencies

```bash
pip install openai>=1.0
pip install google-generativeai>=0.3
pip install -r requirements.txt
```

---

## Debugging

**Available providers:**
```python
available_providers = gateway.get_available_providers()
print([p.value for p in available_providers])
```

**Logging:**
```python
import logging
logging.getLogger("app.providers.gemini").setLevel(logging.DEBUG)
```

**Test:**
```python
from app.services.ai_service import initialize_ai_providers, get_ai_gateway

initialize_ai_providers()
gateway = get_ai_gateway()

response = await gateway.send_message(
    user_id=123,
    message="Hello",
    system_prompt="You are a helpful assistant"
)
```
