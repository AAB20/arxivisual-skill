"""manim-voiceover speech service backed by Gemini TTS (Google AI Studio).

The API key is read from the environment (GEMINI_API_KEY, or GOOGLE_API_KEY) and is
never written anywhere by this code. Get a key at https://aistudio.google.com/apikey
and set it yourself, e.g. in PowerShell:
    [Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "<your key>", "User")

Settings (environment variables, all optional):
    AXV_GEMINI_MODEL   default gemini-3.8-flash-tts (also: gemini-3.8-flash-lite-tts)
    AXV_GEMINI_VOICE   prebuilt voice, default Charon (others: Kore, Puck, Orus, Aoede, ...)
    AXV_GEMINI_STYLE   delivery instruction; default depends on the narration language
"""
from __future__ import annotations

import base64
import io
import os
import time
import wave
from pathlib import Path

from manim_voiceover.services.base import SpeechService

DEFAULT_MODEL = "gemini-3.8-flash-tts"
DEFAULT_VOICE = "Charon"

# Prebuilt Gemini voices (Google AI Studio docs, 2026-12).
GEMINI_VOICES = {
    "Zephyr", "Puck", "Charon", "Kore", "Fenrir", "Leda", "Orus", "Aoede", "Callirrhoe", "Autonoe",
    "Enceladus", "Iapetus", "Umbriel", "Algieba", "Despina", "Erinome", "Algenib", "Rasalgethi",
    "Laomedeia", "Achernar", "Alnilam", "Schedar", "Gacrux", "Pulcherrima", "Achird",
    "Zubenelgenubi", "Vindemiatrix", "Sadachbia", "Sadaltager", "Sulafat",
}

DEFAULT_STYLES = {
    "ar": "Modern Standard Arabic with correct classical pronunciation; a calm, clear teacher explaining "
          "a technical idea; steady pace; English technical terms pronounced in English",
    "tr": "Standard Istanbul Turkish; a calm, clear teacher explaining a technical idea; steady pace",
    "en": "A calm, clear teacher explaining a technical idea; steady, friendly pace",
}


def api_key() -> str | None:
    raw = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    # People copy the "<your key>" placeholder's brackets or quotes along with the key.
    key = (raw or "").strip().strip("\"'<>`").strip()
    return key or None


class GeminiTTSService(SpeechService):
    def __init__(self, voice: str | None = None, lang: str = "en", model: str | None = None,
                 style: str | None = None, **kwargs):
        self.voice = voice or os.environ.get("AXV_GEMINI_VOICE") or DEFAULT_VOICE
        self.model = model or os.environ.get("AXV_GEMINI_MODEL") or DEFAULT_MODEL
        self.style = style or os.environ.get("AXV_GEMINI_STYLE") or DEFAULT_STYLES.get(lang, DEFAULT_STYLES["en"])
        super().__init__(**kwargs)

    def generate_from_text(self, text: str, cache_dir: str | None = None, path: str | None = None, **kwargs) -> dict:
        if cache_dir is None:
            cache_dir = self.cache_dir

        input_data = {
            "input_text": text,
            "service": "gemini-tts",
            "config": {"model": self.model, "voice": self.voice, "style": self.style},
        }
        cached = self.get_cached_result(input_data, cache_dir)
        if cached is not None:
            return cached

        audio_path = path or (self.get_audio_basename(input_data) + ".wav")
        out = Path(cache_dir) / audio_path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(synthesize(text, self.voice, self.model, self.style))

        return {"input_text": text, "input_data": input_data, "original_audio": audio_path}


def synthesize(text: str, voice: str, model: str, style: str, attempts: int = 5) -> bytes:
    """Return WAV bytes for text. Retries rate limits and server errors with backoff."""
    key = api_key()
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set (get one at https://aistudio.google.com/apikey).")
    from google import genai

    client = genai.Client(api_key=key, http_options={"api_version": "v1beta"})
    content = {"type": "text", "text": text}
    if style:
        content["annotations"] = [{"type": "speech_metadata", "style": style}]

    last_err: Exception | None = None
    for i in range(attempts):
        try:
            res = client.interactions.create(
                model=model,
                input=[{"type": "user_input", "content": [content]}],
                response_format={"type": "audio"},
                generation_config={"speech_config": [{"voice": voice}]},
            )
            data = base64.b64decode(res.output_audio.data)
            if data:
                return _as_wav(data)
            last_err = RuntimeError("empty audio")
        except Exception as e:
            last_err = e
            msg = str(e)
            # Bad key, bad model or bad request: retrying will not help.
            if any(s in msg for s in ("API_KEY_INVALID", "PERMISSION_DENIED", "NOT_FOUND", "INVALID_ARGUMENT")):
                break
        time.sleep(min(60, 4 * 2 ** i))  # 429 / 5xx / network: back off
    raise RuntimeError(f"Gemini TTS failed ({model}, voice {voice}): {last_err}")


def _as_wav(data: bytes, rate: int = 24000) -> bytes:
    """Gemini returns WAV; wrap headerless 16-bit mono PCM if it ever comes back raw."""
    if data[:4] == b"RIFF":
        return data
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data)
    return buf.getvalue()
