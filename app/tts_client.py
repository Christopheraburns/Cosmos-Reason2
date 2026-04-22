from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4


@dataclass
class TtsConfig:
    engine: str
    voice_dir: Path
    default_voice: str
    max_chars: int
    timeout_seconds: int
    output_dir: Path


class TtsClient:
    def __init__(self, config: TtsConfig) -> None:
        self._config = config
        self._config.voice_dir.mkdir(parents=True, exist_ok=True)
        self._config.output_dir.mkdir(parents=True, exist_ok=True)

    def list_voices(self) -> list[str]:
        voices: list[str] = []
        for path in self._config.voice_dir.glob("*.onnx"):
            voices.append(path.stem)
        voices.sort()
        return voices

    def default_voice(self) -> str | None:
        value = self._config.default_voice.strip()
        return value or None

    def readiness(self) -> tuple[bool, str]:
        if self._config.engine != "piper":
            return False, f"Unsupported TTS engine '{self._config.engine}'."
        if shutil.which("piper") is None:
            return False, "piper is not installed or not in PATH."
        voices = self.list_voices()
        if not voices:
            return False, f"No voice models found in '{self._config.voice_dir}'."
        if self._config.default_voice and self._config.default_voice not in voices:
            return False, f"Default voice '{self._config.default_voice}' not found."
        return True, "TTS ready."

    def synthesize(self, text: str, voice: str | None, speed: float) -> tuple[Path, str]:
        text = text.strip()
        if not text:
            raise ValueError("Text is required.")
        if len(text) > self._config.max_chars:
            raise ValueError(f"Text exceeds max length ({self._config.max_chars}).")
        if speed < 0.5 or speed > 2.0:
            raise ValueError("Speed must be between 0.5 and 2.0.")

        chosen_voice = (voice or self._config.default_voice).strip()
        if not chosen_voice:
            raise ValueError("Voice is required.")
        model_path = self._config.voice_dir / f"{chosen_voice}.onnx"
        if not model_path.exists():
            raise ValueError(f"Voice model not found: {model_path.name}")

        output_path = self._config.output_dir / f"{uuid4().hex}.wav"
        cmd = [
            "piper",
            "--model",
            str(model_path),
            "--output_file",
            str(output_path),
            "--length_scale",
            str(1.0 / speed),
        ]
        proc = subprocess.run(
            cmd,
            input=text,
            text=True,
            capture_output=True,
            check=False,
            timeout=self._config.timeout_seconds,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"TTS synthesis failed: {proc.stderr[-1000:]}")
        return output_path, chosen_voice
