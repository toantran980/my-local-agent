import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location(
    "prepare_nlp_dataset", ROOT / "scripts" / "prepare-nlp-dataset.py"
)
prep = importlib.util.module_from_spec(spec)
sys.modules["prepare_nlp_dataset"] = prep
spec.loader.exec_module(prep)


def test_requires_opt_in_before_reading_or_writing(tmp_path, capsys):
    output = tmp_path / "workspace" / "out.jsonl"

    exit_code = prep.main(
        [
            "--workspace-dir",
            str(tmp_path / "workspace"),
            "--audit-dir",
            str(tmp_path / "audit"),
            "--output",
            str(output),
        ]
    )

    assert exit_code == 0
    assert not output.exists()
    assert "Opt-in required" in capsys.readouterr().out


def test_exports_redacted_audit_prompts_and_excludes_eval_cases(tmp_path, capsys):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    audit_dir = tmp_path / "audit"
    audit_dir.mkdir()
    eval_cases = tmp_path / "eval.json"
    eval_cases.write_text(
        json.dumps(
            [{"id": "p1", "text": "Battery life improved noticeably.", "label": "positive"}]
        ),
        encoding="utf-8",
    )
    audit_log = audit_dir / "2026-12-12.jsonl"
    events = [
        {"event": "run_started", "prompt": "Battery life improved noticeably."},
        {
            "event": "run_started",
            "prompt": (
                "Check api_key=secret123 and Bearer abc.def for user@example.com "
                r"under C:\Users\alice\repo and /home/alice/notes"
            ),
        },
        {
            "event": "run_started",
            "prompt": (
                "Check api_key=secret123 and Bearer abc.def for user@example.com "
                r"under C:\Users\alice\repo and /home/alice/notes"
            ),
        },
        {"event": "tool_called", "tool": "read_file", "result": "ignored event"},
        {"event": "run_started", "prompt": "short"},
    ]
    audit_log.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    output = workspace / "nlp" / "candidates.jsonl"

    exit_code = prep.main(
        [
            "--opt-in",
            "--source",
            "audit",
            "--audit-dir",
            str(audit_dir),
            "--workspace-dir",
            str(workspace),
            "--eval-cases",
            str(eval_cases),
            "--output",
            str(output),
        ]
    )

    assert exit_code == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["written"] == 1
    assert summary["skipped_eval_overlap"] == 1
    assert summary["skipped_duplicate"] == 1
    assert summary["skipped_short"] == 1

    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    text = rows[0]["text"]
    assert rows[0]["redacted"] is True
    assert "secret123" not in text
    assert "abc.def" not in text
    assert "user@example.com" not in text
    assert "alice" not in text
    assert "api_key=[REDACTED]" in text
    assert "Bearer [REDACTED]" in text
    assert "[EMAIL]" in text
    assert "<USER_HOME>" in text


def test_rejects_output_outside_workspace_and_sensitive_inputs(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside.jsonl"
    secret = workspace / ".env"
    secret.write_text("API_KEY=1234567890123", encoding="utf-8")

    with pytest.raises(ValueError, match="escapes allowed directory"):
        prep.main(
            [
                "--opt-in",
                "--workspace-dir",
                str(workspace),
                "--output",
                str(outside),
            ]
        )

    with pytest.raises(ValueError, match="sensitive file is denied"):
        prep.main(
            [
                "--opt-in",
                "--source",
                "files",
                "--workspace-dir",
                str(workspace),
                "--input",
                ".env",
                "--output",
                "out.jsonl",
            ]
        )
