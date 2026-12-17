import importlib.util
import io
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
CASES_PATH = ROOT / "eval" / "nlp" / "classify-text-cases.json"
EXPECTED_SINGLE_LABEL = 15
EXPECTED_MULTI_LABEL = 12
MIN_LABELS = 2

spec = importlib.util.spec_from_file_location(
    "eval_classify_text", ROOT / "scripts" / "eval-classify-text.py"
)
eval_classify_text = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eval_classify_text)


def test_classify_text_eval_set_has_valid_single_and_multi_label_cases():
    data = json.loads(CASES_PATH.read_text(encoding="utf-8"))

    assert set(data) == {"single_label", "multi_label"}
    single = data["single_label"]
    multi = data["multi_label"]
    assert len(single) == EXPECTED_SINGLE_LABEL
    assert len(multi) == EXPECTED_MULTI_LABEL

    seen_ids = set()
    for case in single:
        assert case["id"] not in seen_ids
        seen_ids.add(case["id"])
        assert isinstance(case["text"], str) and case["text"].strip()
        assert isinstance(case["labels"], list) and len(case["labels"]) >= MIN_LABELS
        assert case["expected"] in case["labels"]
    for case in multi:
        assert case["id"] not in seen_ids
        seen_ids.add(case["id"])
        assert isinstance(case["text"], str) and case["text"].strip()
        assert isinstance(case["labels"], list) and len(case["labels"]) >= MIN_LABELS
        assert isinstance(case["expected"], list) and case["expected"]
        assert all(label in case["labels"] for label in case["expected"])
        assert len(set(case["expected"])) == len(case["expected"])


def test_score_single_label_reports_accuracy_macro_f1_and_confusion():
    cases = [
        {"id": "a", "text": "x", "labels": ["billing", "tech", "account"], "expected": "billing"},
        {"id": "b", "text": "x", "labels": ["billing", "tech", "account"], "expected": "tech"},
        {"id": "c", "text": "x", "labels": ["billing", "tech", "account"], "expected": "account"},
        {"id": "d", "text": "x", "labels": ["billing", "tech", "account"], "expected": "account"},
    ]
    preds = ["billing", "billing", "account", "account"]

    summary = eval_classify_text.score_single_label(cases, preds)

    assert summary["accuracy"] == pytest.approx(0.75)
    assert summary["per_class"]["tech"]["f1"] == pytest.approx(0.0)
    assert summary["per_class"]["account"]["recall"] == pytest.approx(1.0)
    assert summary["confusion"]["tech"] == {"billing": 1}


def test_score_multi_label_reports_exact_match_and_f1():
    cases = [
        {
            "id": "a",
            "text": "x",
            "labels": ["billing", "tech", "account"],
            "expected": ["billing", "account"],
        },
        {"id": "b", "text": "x", "labels": ["billing", "tech", "account"], "expected": ["tech"]},
    ]
    preds = [["billing", "account"], ["tech", "account"]]

    summary = eval_classify_text.score_multi_label(cases, preds)

    assert summary["exact_match"] == pytest.approx(0.5)
    assert summary["per_label"]["billing"]["f1"] == pytest.approx(1.0)
    assert summary["per_label"]["tech"]["precision"] == pytest.approx(1.0)
    assert summary["per_label"]["tech"]["recall"] == pytest.approx(1.0)
    assert summary["per_label"]["account"]["precision"] == pytest.approx(0.5)
    assert 0.0 <= summary["micro_f1"] <= 1.0


def test_ollama_predict_single_and_multi(monkeypatch):
    single = [
        {"id": "s1", "text": "refund", "labels": ["billing", "tech"], "expected": "billing"},
    ]
    multi = [
        {
            "id": "m1",
            "text": "refund and locked out",
            "labels": ["billing", "tech"],
            "expected": ["billing", "tech"],
        },
    ]
    responses = iter(
        [
            io.BytesIO(json.dumps({"response": '{"label":"billing"}'}).encode()),
            io.BytesIO(json.dumps({"response": '{"labels":["billing","tech"]}'}).encode()),
        ]
    )
    seen_prompts = []

    def fake_urlopen(request, timeout):
        assert request.full_url == "http://ollama.local:11434/api/generate"
        body = json.loads(request.data.decode("utf-8"))
        assert body["options"] == {"temperature": 0, "seed": 0}
        seen_prompts.append(body["prompt"])
        return next(responses)

    monkeypatch.setattr(eval_classify_text.urllib.request, "urlopen", fake_urlopen)

    assert eval_classify_text.ollama_predict_single(
        single, "qwen3:8b", "http://ollama.local:11434", describe_labels=True
    ) == ["billing"]
    assert eval_classify_text.ollama_predict_multi(
        multi, "qwen3:8b", "http://ollama.local:11434", describe_labels=True
    ) == [["billing", "tech"]]
    assert "description" in seen_prompts[0]
    assert "every label that clearly applies" in seen_prompts[1]


def test_classifier_predict_single_and_multi(monkeypatch):
    single = [
        {"id": "s1", "text": "refund please", "labels": ["billing", "tech"], "expected": "billing"}
    ]
    multi = [
        {
            "id": "m1",
            "text": "crash and refund",
            "labels": ["billing", "tech", "account"],
            "expected": ["billing", "tech"],
        }
    ]

    def fake_pipeline(task, model=None):
        assert task == "zero-shot-classification"

        def run(text, candidate_labels=None, multi_label=False):
            if not multi_label:
                return {"labels": ["billing", "tech"], "scores": [0.9, 0.1]}
            return {
                "labels": ["billing", "tech", "account"],
                "scores": [0.8, 0.7, 0.2],
            }

        return run

    fake_transformers = type("T", (), {"pipeline": fake_pipeline})
    monkeypatch.setitem(eval_classify_text.sys.modules, "transformers", fake_transformers)
    assert eval_classify_text.classifier_predict_single(single, "fake-model") == ["billing"]
    assert eval_classify_text.classifier_predict_multi(multi, "fake-model", threshold=0.5) == [
        ["billing", "tech"]
    ]
