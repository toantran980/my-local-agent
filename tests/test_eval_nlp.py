import json
from collections import Counter
from pathlib import Path

CASES_PATH = Path(__file__).parent.parent / "eval" / "nlp" / "sentiment-cases.json"
EXPECTED_LABELS = {"positive", "negative", "neutral"}
EXPECTED_CASES_PER_LABEL = 8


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
