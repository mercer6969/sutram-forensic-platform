"""Speech-to-text for voice notes and audio files (Hugging Face Whisper, loaded lazily)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

ASR_MODEL = os.environ.get("ASR_MODEL", "openai/whisper-small")
AUDIO_EXT = {".opus", ".ogg", ".m4a", ".mp3", ".wav", ".amr", ".aac", ".3gp"}


@lru_cache(maxsize=1)
def _asr():
    from transformers import pipeline  # type: ignore
    return pipeline("automatic-speech-recognition", model=ASR_MODEL, chunk_length_s=30)


def transcribe(path: str | Path) -> dict:
    """Return {'text': ..., 'language': ...}. Requires transformers, torch and ffmpeg."""
    out = _asr()(str(path), return_timestamps=False, generate_kwargs={"task": "transcribe"})
    return {"text": out["text"].strip(), "model": ASR_MODEL}


def find_audio(case_dir: str | Path) -> list[Path]:
    return [p for p in Path(case_dir).rglob("*") if p.suffix.lower() in AUDIO_EXT]
