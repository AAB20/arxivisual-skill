"""Offline speech for Manim scenes in Studyvisual: no text leaves the computer.

SystemTTSService  this computer's own voices (Windows System.Speech, macOS `say`, espeak-ng), via svlib.video
SilentService     no voice: a silent track as long as the sentence takes to read, so captions still time right

Both write MP3 (manim-voiceover measures MP3 length) into the voiceover cache.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from manim_voiceover.services.base import SpeechService


def _ffmpeg(*args: str) -> None:
    subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-v", "error", "-y", *args], check=True,
                   stdin=subprocess.DEVNULL, capture_output=True)


def reading_seconds(text: str) -> float:
    return max(1.5, len(re.findall(r"\w+", text)) / 2.3 + 0.6)


class _Base(SpeechService):
    service = "sv"

    def config(self) -> dict:
        return {}

    def generate_from_text(self, text: str, cache_dir: str | None = None, path: str | None = None, **kwargs) -> dict:
        cache_dir = cache_dir or self.cache_dir
        input_data = {"input_text": text, "service": self.service, "config": self.config()}
        cached = self.get_cached_result(input_data, cache_dir)
        if cached is not None:
            return cached
        audio_path = path or (self.get_audio_basename(input_data) + ".mp3")
        out = Path(cache_dir) / audio_path
        out.parent.mkdir(parents=True, exist_ok=True)
        self.synthesize(text, out)
        return {"input_text": text, "input_data": input_data, "original_audio": audio_path}

    def synthesize(self, text: str, out: Path) -> None:
        raise NotImplementedError


class SilentService(_Base):
    service = "silent"

    def synthesize(self, text: str, out: Path) -> None:
        _ffmpeg("-f", "lavfi", "-t", f"{reading_seconds(text):.2f}", "-i", "anullsrc=r=44100:cl=mono",
                "-c:a", "libmp3lame", "-b:a", "64k", str(out))


class SystemTTSService(_Base):
    """voice is a pick_voice id: sapi:NAME, say:NAME or espeak:CODE."""
    service = "system"

    def __init__(self, voice: str, **kwargs):
        self.voice = voice
        super().__init__(**kwargs)

    def config(self) -> dict:
        return {"voice": self.voice}

    def synthesize(self, text: str, out: Path) -> None:
        from svlib.video import speak

        with tempfile.TemporaryDirectory(prefix="sv-tts-") as td:
            raw = speak(self.voice, text, Path(td), "line")
            _ffmpeg("-i", str(raw), "-c:a", "libmp3lame", "-b:a", "128k", str(out))
