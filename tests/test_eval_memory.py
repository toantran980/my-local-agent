import importlib.util
from pathlib import Path

import pytest

MIN_CASES = 4

pytest.importorskip("mcp.server.fastmcp")

spec = importlib.util.spec_from_file_location(
    "eval_memory", Path(__file__).parent.parent / "scripts" / "eval-memory.py"
)
evaluation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluation)


def test_memory_eval_cases_have_distinct_expected_files():
    cases = __import__("json").loads(
        (evaluation.MEMORY_DIR / "cases.json").read_text(encoding="utf-8")
    )
    assert len(cases) >= MIN_CASES
    assert {case["expected"] for case in cases} == {"verified-runs.md", "distractor.md"}

