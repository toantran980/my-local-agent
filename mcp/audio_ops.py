"""MCP audio transcription using a local faster-whisper model."""

from __future__ import annotations

import os
import wave
from functools import lru_cache
from pathlib import Path

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("audio-ops")

SUPPORTED_AUDIO_SUFFIXES = {".flac", ".m4a", ".mp3", ".ogg", ".wav", ".webm"}
DEFAULT_MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_LANGUAGE_CHARS = 16
MAX_TRANSCRIPTION_CHARS = 20_000
MAX_SYNTHESIS_CHARS = 5_000
DEFAULT_MAX_SYNTHESIS_BYTES = 50 * 1024 * 1024


def _audio_roots() -> list[Path]:
    configured = os.environ.get("AUDIO_DIRS", "/workspace")
    roots = [Path(value).expanduser().resolve() for value in configured.split(os.pathsep) if value]
    if not roots:
        raise ValueError("AUDIO_DIRS must contain at least one directory")
    return roots


def _resolve_audio(audio_path: str) -> Path:
    if not audio_path.strip():
        raise ValueError("audio_path must not be empty")

    roots = _audio_roots()
    candidate = Path(audio_path).expanduser()
    candidates = [candidate] if candidate.is_absolute() else [root / candidate for root in roots]
    for path in candidates:
        try:
            resolved = path.resolve(strict=True)
        except FileNotFoundError:
            continue
        if not any(resolved.is_relative_to(root) for root in roots):
            raise ValueError("audio_path must be inside a configured AUDIO_DIRS directory")
        if not resolved.is_file():
            raise ValueError("audio_path must refer to a file")
        if resolved.suffix.lower() not in SUPPORTED_AUDIO_SUFFIXES:
            formats = ", ".join(sorted(SUPPORTED_AUDIO_SUFFIXES))
            raise ValueError(f"audio must use a supported format: {formats}")
        maximum = int(os.environ.get("AUDIO_MAX_BYTES", DEFAULT_MAX_AUDIO_BYTES))
        if maximum <= 0:
            raise ValueError("AUDIO_MAX_BYTES must be positive")
        if resolved.stat().st_size > maximum:
            raise ValueError(f"audio exceeds the configured {maximum}-byte size limit")
        return resolved
    raise ValueError("audio_path was not found inside a configured AUDIO_DIRS directory")


def _resolve_voice_model() -> Path:
    model_path = Path(
        os.environ.get("PIPER_MODEL", "/workspace/voices/en_US-lessac-medium.onnx")
    ).expanduser()
    try:
        resolved = model_path.resolve(strict=True)
    except FileNotFoundError as exc:
        raise ValueError(f"Piper voice model was not found: {model_path}") from exc
    if not any(resolved.is_relative_to(root) for root in _audio_roots()):
        raise ValueError("PIPER_MODEL must be inside a configured AUDIO_DIRS directory")
    if not resolved.is_file() or resolved.suffix.lower() != ".onnx":
        raise ValueError("PIPER_MODEL must refer to an ONNX voice model file")
    config_path = Path(f"{resolved}.json")
    try:
        resolved_config = config_path.resolve(strict=True)
    except FileNotFoundError as exc:
        raise ValueError(f"Piper voice config was not found: {config_path}") from exc
    if not any(resolved_config.is_relative_to(root) for root in _audio_roots()):
        raise ValueError("Piper voice config must be inside a configured AUDIO_DIRS directory")
    if not resolved_config.is_file():
        raise ValueError(f"Piper voice config is not a file: {resolved_config}")
    return resolved


def _resolve_output(output_path: str) -> Path:
    if not output_path.strip():
        raise ValueError("output_path must not be empty")

    roots = _audio_roots()
    candidate = Path(output_path).expanduser()
    candidates = [candidate] if candidate.is_absolute() else [root / candidate for root in roots]
    for path in candidates:
        resolved = path.resolve(strict=False)
        if not any(resolved.is_relative_to(root) for root in roots):
            raise ValueError("output_path must be inside a configured AUDIO_DIRS directory")
        if resolved.suffix.lower() != ".wav":
            raise ValueError("output_path must use the .wav extension")
        if resolved.exists():
            raise ValueError("output_path already exists; choose a new filename")
        if not resolved.parent.is_dir():
            raise ValueError("output_path parent directory must already exist")
        return resolved
    raise ValueError("output_path must be inside a configured AUDIO_DIRS directory")


@lru_cache(maxsize=2)
def _load_model():
    from faster_whisper import WhisperModel  # noqa: PLC0415

    return WhisperModel(
        os.environ.get("WHISPER_MODEL", "small"),
        device=os.environ.get("WHISPER_DEVICE", "cpu"),
        compute_type=os.environ.get("WHISPER_COMPUTE_TYPE", "int8"),
    )


@lru_cache(maxsize=2)
def _load_piper_voice(model_path: str):
    from piper_tts import PiperVoice  # noqa: PLC0415

    return PiperVoice.load(model_path)


@mcp.tool()
def transcribe_audio(audio_path: str, language: str | None = None) -> str:
    """Transcribe an allowed local audio file using faster-whisper.

    Reads audio only from AUDIO_DIRS (default /workspace). Model inference runs
    locally; the model may be downloaded from Hugging Face on first use.
    """
    try:
        resolved = _resolve_audio(audio_path)
        maximum = int(os.environ.get("AUDIO_MAX_BYTES", DEFAULT_MAX_AUDIO_BYTES))
        if language is not None:
            language = language.strip()
            if not language:
                return "Language must not be empty when provided."
            if len(language) > MAX_LANGUAGE_CHARS:
                return f"Language exceeds the {MAX_LANGUAGE_CHARS}-character limit."
        with resolved.open("rb") as audio_file:
            if os.fstat(audio_file.fileno()).st_size > maximum:
                raise ValueError("audio grew beyond the configured size limit while opening")
        segments, _ = _load_model().transcribe(
            str(resolved),
            language=language,
            vad_filter=True,
        )
        text = " ".join(segment.text.strip() for segment in segments if segment.text.strip())
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        return f"Audio transcription failed: {exc}"

    if not text:
        return "No speech was detected."
    if len(text) > MAX_TRANSCRIPTION_CHARS:
        return text[:MAX_TRANSCRIPTION_CHARS] + "\n[Transcription truncated.]"
    return text


@mcp.tool()
def speak_text(text: str, output_path: str) -> str:
    """Write speech from text to a new WAV file inside AUDIO_DIRS.

    Uses the locally installed Piper voice model configured by PIPER_MODEL.
    """
    if not text.strip():
        return "Text must not be empty."
    if len(text) > MAX_SYNTHESIS_CHARS:
        return f"Text exceeds the {MAX_SYNTHESIS_CHARS}-character limit."

    resolved_output: Path | None = None
    output_created = False
    try:
        model_path = _resolve_voice_model()
        resolved_output = _resolve_output(output_path)
        maximum = int(os.environ.get("PIPER_MAX_OUTPUT_BYTES", DEFAULT_MAX_SYNTHESIS_BYTES))
        if maximum <= 0:
            raise ValueError("PIPER_MAX_OUTPUT_BYTES must be positive")

        voice = _load_piper_voice(str(model_path))
        with resolved_output.open("xb") as output_file:
            output_created = True
            with wave.open(output_file, "wb") as wav_file:
                voice.synthesize_wav(text, wav_file)
        if resolved_output.stat().st_size > maximum:
            raise ValueError(f"generated audio exceeds the configured {maximum}-byte size limit")
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        if output_created and resolved_output is not None:
            try:
                resolved_output.unlink(missing_ok=True)
            except OSError as cleanup_error:
                return (
                    f"Text-to-speech failed: {exc}; "
                    f"partial output cleanup failed: {cleanup_error}"
                )
        return f"Text-to-speech failed: {exc}"

    return f"Speech saved to {resolved_output}"


if __name__ == "__main__":
    mcp.run()
