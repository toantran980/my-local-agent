import importlib.util
import io
import json
import sys
import types
from pathlib import Path

import pytest

pytest.importorskip("mcp.server.fastmcp")

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("nlp_ops", ROOT / "mcp" / "nlp_ops.py")
nlp = importlib.util.module_from_spec(spec)
sys.modules["nlp_ops"] = nlp
spec.loader.exec_module(nlp)


def test_classify_sentiment_uses_ollama_and_redacts_secrets(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://ollama.local:11434")
    monkeypatch.setenv("NLP_MODEL", "qwen3:8b")
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data)
        return io.BytesIO(json.dumps({"response": '{"label": "positive"}'}).encode())

    monkeypatch.setattr(nlp.urllib.request, "urlopen", fake_urlopen)

    result = json.loads(
        nlp.classify_sentiment("Setup worked cleanly even with api_key=supersecret123.")
    )

    assert result == {"label": "positive", "backend": "ollama", "model": "qwen3:8b"}
    assert captured["url"] == "http://ollama.local:11434/api/generate"
    assert captured["payload"]["model"] == "qwen3:8b"
    assert captured["payload"]["format"]["properties"]["label"]["enum"] == [
        "negative",
        "neutral",
        "positive",
    ]
    assert "supersecret123" not in captured["payload"]["prompt"]
    assert "api_key=[REDACTED]" in captured["payload"]["prompt"]


def test_classify_sentiment_transformers_backend(monkeypatch):
    monkeypatch.setenv("NLP_CLASSIFIER_MODEL", "fake/sentiment-model")
    calls = {}

    def fake_pipeline(task, **kwargs):
        calls["task"] = task
        calls["kwargs"] = kwargs
        return lambda text: [
            [
                {"label": "negative", "score": 0.05},
                {"label": "neutral", "score": 0.15},
                {"label": "positive", "score": 0.80},
            ]
        ]

    monkeypatch.setitem(sys.modules, "transformers", types.SimpleNamespace(pipeline=fake_pipeline))
    nlp._load_hf_pipeline.cache_clear()
    try:
        raw = nlp.classify_sentiment("Battery life improved.", backend="transformers")
        result = json.loads(raw)
    finally:
        nlp._load_hf_pipeline.cache_clear()

    assert result == {
        "label": "positive",
        "score": 0.8,
        "backend": "transformers",
        "model": "fake/sentiment-model",
    }
    assert calls["task"] == "text-classification"
    assert calls["kwargs"]["model"] == "fake/sentiment-model"


def test_classify_sentiment_transformers_rejects_unmapped_labels(monkeypatch):
    def fake_pipeline(task, **kwargs):
        return lambda text: [[{"label": "LABEL_0", "score": 0.9}]]

    monkeypatch.setitem(sys.modules, "transformers", types.SimpleNamespace(pipeline=fake_pipeline))
    nlp._load_hf_pipeline.cache_clear()
    try:
        result = nlp.classify_sentiment("Hello.", backend="transformers")
    finally:
        nlp._load_hf_pipeline.cache_clear()

    assert "NLP classification failed" in result
    assert "not mapped" in result


def test_classify_sentiment_reports_missing_transformers(monkeypatch):
    monkeypatch.setitem(sys.modules, "transformers", None)
    nlp._load_hf_pipeline.cache_clear()
    try:
        result = nlp.classify_sentiment("Hello.", backend="transformers")
    finally:
        nlp._load_hf_pipeline.cache_clear()

    assert "NLP classification failed" in result
    assert "transformers backend requires transformers and torch" in result


def test_classify_text_custom_labels_single_and_multi(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://ollama.local:11434")
    responses = iter(
        [
            '{"label": "billing"}',
            '{"labels": ["Bug", "performance", "bug"]}',
        ]
    )

    def fake_urlopen(request, timeout):
        return io.BytesIO(json.dumps({"response": next(responses)}).encode())

    monkeypatch.setattr(nlp.urllib.request, "urlopen", fake_urlopen)

    single = json.loads(
        nlp.classify_text("Invoice total looks wrong.", ["Billing", "Bug", "billing"])
    )
    multi = json.loads(
        nlp.classify_text(
            "App freezes and consumes too much RAM.",
            ["Bug", "Performance", "Docs"],
            multi_label=True,
        )
    )

    assert single == {"backend": "ollama", "model": "qwen3:8b", "label": "Billing"}
    assert multi == {"backend": "ollama", "model": "qwen3:8b", "labels": ["Bug", "Performance"]}


def test_classify_text_validates_inputs(monkeypatch):
    monkeypatch.setenv("NLP_MAX_TEXT_CHARS", "10")
    monkeypatch.setenv("NLP_MAX_LABELS", "3")

    assert "must not be empty" in nlp.classify_text("   ", ["A", "B"])
    assert "10-character limit" in nlp.classify_text("x" * 11, ["A", "B"])
    assert "at least 2 distinct labels" in nlp.classify_text("ok", ["OnlyOne"])
    assert "3-label limit" in nlp.classify_text("ok", ["A", "B", "C", "D"])


def test_classify_file_reads_allowed_workspace_file(tmp_path, monkeypatch):
    note = tmp_path / "feedback.txt"
    note.write_text("Support answered fast and solved the issue.", encoding="utf-8")
    monkeypatch.setenv("NLP_TEXT_DIRS", str(tmp_path))
    monkeypatch.setenv("OLLAMA_URL", "http://ollama.local:11434")

    def fake_urlopen(request, timeout):
        return io.BytesIO(json.dumps({"response": '{"label": "Support"}'}).encode())

    monkeypatch.setattr(nlp.urllib.request, "urlopen", fake_urlopen)

    result = json.loads(nlp.classify_file("feedback.txt", labels=["Support", "Sales"]))

    assert result == {
        "backend": "ollama",
        "model": "qwen3:8b",
        "label": "Support",
        "file_path": str(note),
    }


def test_classify_file_enforces_allowlist_sensitive_and_size_limits(tmp_path, monkeypatch):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    env_file = allowed / ".env"
    env_file.write_text("TOKEN=123", encoding="utf-8")
    big_file = allowed / "big.txt"
    big_file.write_text("hello world", encoding="utf-8")

    monkeypatch.setenv("NLP_TEXT_DIRS", str(allowed))
    monkeypatch.setenv("NLP_MAX_FILE_BYTES", "5")

    assert "NLP_TEXT_DIRS" in nlp.classify_file(str(outside))
    assert "sensitive files" in nlp.classify_file(".env")
    assert "5-byte size limit" in nlp.classify_file("big.txt")


def test_mcpo_config_registers_nlp_ops():
    config = json.loads((ROOT / "mcpo" / "config.json").read_text(encoding="utf-8"))
    server = config["mcpServers"]["nlp_ops"]

    assert server["command"] == "python"
    assert server["args"] == ["/opt/mcp/nlp_ops.py"]
    assert server["env"]["NLP_BACKEND"] == "ollama"
    assert server["env"]["NLP_TEXT_DIRS"] == "/workspace"
