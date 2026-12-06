import importlib.util
import sys
import types
import wave
from pathlib import Path

import pytest

pytest.importorskip("mcp.server.fastmcp")

spec = importlib.util.spec_from_file_location(
    "audio_ops", Path(__file__).parent.parent / "mcp" / "audio_ops.py"
)
audio = importlib.util.module_from_spec(spec)
sys.modules["audio_ops"] = audio
spec.loader.exec_module(audio)


def test_transcribe_audio_uses_local_model_and_language(tmp_path, monkeypatch):
    source = tmp_path / "sample.wav"
    source.write_bytes(b"audio")
    monkeypatch.setenv("AUDIO_DIRS", str(tmp_path))
    calls = {}

    class FakeWhisperModel:
        def __init__(self, model, *, device, compute_type):
            calls["model"] = model
            calls["device"] = device
            calls["compute_type"] = compute_type

        def transcribe(self, audio_path, *, language, vad_filter):
            calls["audio_path"] = audio_path
            calls["language"] = language
            calls["vad_filter"] = vad_filter
            segments = [
                types.SimpleNamespace(text=" hello "),
                types.SimpleNamespace(text="world"),
            ]
            return iter(segments), None

    monkeypatch.setitem(
        sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeWhisperModel)
    )
    audio._load_model.cache_clear()
    try:
        result = audio.transcribe_audio("sample.wav", language="en")
    finally:
        audio._load_model.cache_clear()

    assert result == "hello world"
    assert calls["model"] == "small"
    assert calls["device"] == "cpu"
    assert calls["compute_type"] == "int8"
    assert calls["audio_path"] == str(source)
    assert calls["language"] == "en"
    assert calls["vad_filter"] is True


def test_transcribe_audio_rejects_paths_outside_allowed_roots(tmp_path, monkeypatch):
    allowed = tmp_path / "allowed"
    outside = tmp_path / "outside.wav"
    allowed.mkdir()
    outside.write_bytes(b"audio")
    monkeypatch.setenv("AUDIO_DIRS", str(allowed))

    result = audio.transcribe_audio(str(outside))

    assert "inside a configured AUDIO_DIRS" in result


def test_transcribe_audio_rejects_oversized_files(tmp_path, monkeypatch):
    source = tmp_path / "large.wav"
    source.write_bytes(b"12345")
    monkeypatch.setenv("AUDIO_DIRS", str(tmp_path))
    monkeypatch.setenv("AUDIO_MAX_BYTES", "4")

    result = audio.transcribe_audio("large.wav")

    assert "exceeds the configured 4-byte size limit" in result


def test_transcribe_audio_reports_missing_dependency(tmp_path, monkeypatch):
    source = tmp_path / "sample.wav"
    source.write_bytes(b"audio")
    monkeypatch.setenv("AUDIO_DIRS", str(tmp_path))
    monkeypatch.delitem(sys.modules, "faster_whisper", raising=False)
    audio._load_model.cache_clear()

    try:
        result = audio.transcribe_audio("sample.wav")
    finally:
        audio._load_model.cache_clear()

    assert "Audio transcription failed" in result
    assert "faster_whisper" in result


def test_speak_text_writes_wav_under_workspace(tmp_path, monkeypatch):
    model_path = tmp_path / "voice.onnx"
    model_path.write_bytes(b"model")
    Path(f"{model_path}.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("AUDIO_DIRS", str(tmp_path))
    monkeypatch.setenv("PIPER_MODEL", str(model_path))
    calls = {}

    class FakePiperVoice:
        @classmethod
        def load(cls, path):
            calls["model_path"] = path
            return cls()

        def synthesize_wav(self, text, wav_file):
            calls["text"] = text
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(22050)
            wav_file.writeframes(b"\0\0")

    piper_module = types.ModuleType("piper_tts")
    piper_module.PiperVoice = FakePiperVoice
    monkeypatch.setitem(sys.modules, "piper_tts", piper_module)
    audio._load_piper_voice.cache_clear()
    try:
        result = audio.speak_text("Hello there.", "spoken.wav")
    finally:
        audio._load_piper_voice.cache_clear()

    output = tmp_path / "spoken.wav"
    assert result == f"Speech saved to {output}"
    assert calls == {"model_path": str(model_path), "text": "Hello there."}
    with wave.open(str(output), "rb") as wav_file:
        assert wav_file.getnframes() == 1


def test_speak_text_rejects_output_outside_workspace(tmp_path, monkeypatch):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    model_path = allowed / "voice.onnx"
    model_path.write_bytes(b"model")
    Path(f"{model_path}.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("AUDIO_DIRS", str(allowed))
    monkeypatch.setenv("PIPER_MODEL", str(model_path))

    result = audio.speak_text("Hello.", "../outside.wav")

    assert "inside a configured AUDIO_DIRS" in result


def test_speak_text_does_not_overwrite_existing_file(tmp_path, monkeypatch):
    model_path = tmp_path / "voice.onnx"
    model_path.write_bytes(b"model")
    Path(f"{model_path}.json").write_text("{}", encoding="utf-8")
    output = tmp_path / "spoken.wav"
    output.write_bytes(b"existing")
    monkeypatch.setenv("AUDIO_DIRS", str(tmp_path))
    monkeypatch.setenv("PIPER_MODEL", str(model_path))

    result = audio.speak_text("Hello.", "spoken.wav")

    assert "already exists" in result
    assert output.read_bytes() == b"existing"
