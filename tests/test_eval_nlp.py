import importlib.util
import io
import json
import sys
import types
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
CASES_PATH = ROOT / "eval" / "nlp" / "sentiment-cases.json"
EXPECTED_LABELS = {"positive", "negative", "neutral"}
EXPECTED_CASES_PER_LABEL = 12

spec = importlib.util.spec_from_file_location("eval_nlp", ROOT / "scripts" / "eval-nlp.py")
eval_nlp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eval_nlp)


def test_sentiment_eval_set_has_balanced_valid_unique_cases():
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))

    assert len(cases) == EXPECTED_CASES_PER_LABEL * len(EXPECTED_LABELS)
    assert all(
        isinstance(case.get("id"), str)
        and case["id"]
        and isinstance(case.get("text"), str)
        and case["text"].strip()
        and case.get("label") in EXPECTED_LABELS
        for case in cases
    )
    assert len({case["id"] for case in cases}) == len(cases)
    assert Counter(case["label"] for case in cases) == {
        label: EXPECTED_CASES_PER_LABEL for label in EXPECTED_LABELS
    }


def test_score_computes_macro_f1_per_class_and_confusion():
    cases = [
        {"id": "1", "text": "bad", "label": "negative"},
        {"id": "2", "text": "ok", "label": "neutral"},
        {"id": "3", "text": "good", "label": "positive"},
        {"id": "4", "text": "great", "label": "positive"},
    ]
    predictions = ["negative", "positive", "positive", "positive"]

    summary = eval_nlp.score(cases, predictions)

    assert summary["accuracy"] == pytest.approx(0.75)
    assert summary["per_class"]["negative"]["f1"] == pytest.approx(1.0)
    assert summary["per_class"]["neutral"]["f1"] == pytest.approx(0.0)
    assert summary["per_class"]["positive"]["precision"] == pytest.approx(2 / 3)
    assert summary["per_class"]["positive"]["recall"] == pytest.approx(1.0)
    assert summary["confusion"]["neutral"] == {"positive": 1}


def test_ollama_predict_reads_constrained_json(monkeypatch):
    cases = [{"id": "c1", "text": "Smooth update.", "label": "positive"}]

    def fake_urlopen(request, timeout):
        assert request.full_url == "http://ollama.local:11434/api/generate"
        return io.BytesIO(json.dumps({"response": '{"label": "positive"}'}).encode())

    monkeypatch.setattr(eval_nlp.urllib.request, "urlopen", fake_urlopen)

    assert eval_nlp.ollama_predict(cases, "qwen3:8b", "http://ollama.local:11434") == ["positive"]


def test_classifier_predict_handles_mapped_and_missing_dependencies(monkeypatch):
    cases = [{"id": "c1", "text": "Smooth update.", "label": "positive"}]

    def fake_pipeline(task, **kwargs):
        return lambda text: [
            [
                {"label": "negative", "score": 0.1},
                {"label": "neutral", "score": 0.2},
                {"label": "positive", "score": 0.7},
            ]
        ]

    monkeypatch.setitem(sys.modules, "transformers", types.SimpleNamespace(pipeline=fake_pipeline))
    assert eval_nlp.classifier_predict(cases, "fake/model") == ["positive"]

    monkeypatch.setitem(sys.modules, "transformers", None)
    with pytest.raises(RuntimeError, match="requires transformers and torch"):
        eval_nlp.classifier_predict(cases, "fake/model")


def test_heuristic_predict_covers_basic_sentiment_and_negation():
    cases = [
        {
            "id": "p",
            "text": "The update fixed the crash and now it is reliable.",
            "label": "positive",
        },
        {"id": "n", "text": "The app crashes and the result is frustrating.", "label": "negative"},
        {"id": "u", "text": "The package includes a cable and a guide.", "label": "neutral"},
        {
            "id": "neg",
            "text": "It is not reliable and syncing never completes.",
            "label": "negative",
        },
    ]

    assert eval_nlp.heuristic_predict(cases) == ["positive", "negative", "neutral", "negative"]
