"""manim-voiceover speech service backed by Microsoft Edge neural voices (edge-tts).

Free, no API key. Good Arabic and Turkish voices, e.g. ar-SA-HamedNeural,
ar-EG-SalmaNeural, tr-TR-AhmetNeural, tr-TR-EmelNeural.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from manim_voiceover.services.base import SpeechService


class EdgeTTSService(SpeechService):
    def __init__(self, voice: str = "en-US-AndrewNeural", rate: str = "+0%", pitch: str = "+0Hz", **kwargs):
        self.voice = voice
        self.rate = rate
        self.pitch = pitch
        super().__init__(**kwargs)

    def generate_from_text(self, text: str, cache_dir: str | None = None, path: str | None = None, **kwargs) -> dict:
        if cache_dir is None:
            cache_dir = self.cache_dir

        input_data = {
            "input_text": text,
            "service": "edge-tts",
            "config": {"voice": self.voice, "rate": self.rate, "pitch": self.pitch},
        }
        cached = self.get_cached_result(input_data, cache_dir)
        if cached is not None:
            return cached

        audio_path = path or (self.get_audio_basename(input_data) + ".mp3")
        out = Path(cache_dir) / audio_path
        out.parent.mkdir(parents=True, exist_ok=True)
        _synthesize(text, self.voice, self.rate, self.pitch, out)

        return {"input_text": text, "input_data": input_data, "original_audio": audio_path}


def _synthesize(text: str, voice: str, rate: str, pitch: str, out: Path, attempts: int = 3) -> None:
    import edge_tts

    last_err: Exception | None = None
    for _ in range(attempts):
        try:
            comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
            if hasattr(comm, "save_sync"):
                comm.save_sync(str(out))
            else:
                asyncio.run(comm.save(str(out)))
            if out.exists() and out.stat().st_size > 0:
                return
        except Exception as e:  # network hiccups are common; retry
            last_err = e
    raise RuntimeError(f"edge-tts failed for voice {voice}: {last_err}")
