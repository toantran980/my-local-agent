#!/usr/bin/env python3
"""Prepare opt-in, redacted NLP dataset candidates confined to workspace/.

Training data collection is disabled unless ``--opt-in`` is explicitly passed.
Fixed evaluation cases are excluded so evaluation data never leaks into
candidate training sets.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_AUDIT_DIR = ROOT / ".agent" / "audit"
DEFAULT_WORKSPACE = ROOT / "workspace"
DEFAULT_EVAL_CASES = ROOT / "eval" / "nlp" / "sentiment-cases.json"
DEFAULT_OUTPUT = DEFAULT_WORKSPACE / "nlp" / "training-candidates.jsonl"

DEFAULT_MAX_RECORDS = 500
DEFAULT_MIN_CHARS = 12
DEFAULT_MAX_CHARS = 4000
MAX_FILE_BYTES = 1_000_000

SENSITIVE_FILE_NAMES = {".env", ".npmrc", ".pypirc", "id_rsa", "id_ed25519"}
SENSITIVE_FILE_SUFFIXES = (".pem", ".key", ".p12", ".pfx")


def redact_text(text: str) -> str:
    """Redact credentials, emails, URLs with userinfo, and user home paths."""
    text = re.sub(
        r"(?i)(api[_-]?key|token|secret|password)\s*([=:])\s*[^\s,;\"']+",
        r"\1\2[REDACTED]",
        text,
    )
    text = re.sub(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [REDACTED]", text)
    text = re.sub(r"\b(?:ghp|gho|ghu|ghs|sk|AIza)[A-Za-z0-9_-]{12,}\b", "[REDACTED_TOKEN]", text)
    text = re.sub(r"(https?://)([^/\s:@]+):([^/\s@]+)@", r"\1[REDACTED]@", text)
    text = re.sub(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[EMAIL]", text)
    text = re.sub(r"[A-Za-z]:\\Users\\[^\\\s\"']+", r"<USER_HOME>", text)
    return re.sub(r"/(?:home|Users)/[^/\s\"']+", "<USER_HOME>", text)


def normalize_for_overlap(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).casefold()


def is_sensitive_path(path: Path) -> bool:
    name = path.name.lower()
    if name in SENSITIVE_FILE_NAMES or name.endswith(SENSITIVE_FILE_SUFFIXES):
        return True
    return name.startswith(".env") and name != ".env.example"


def resolve_under_dir(candidate: Path, allowed_dir: Path, *, must_exist: bool) -> Path:
    base = allowed_dir.resolve()
    target = candidate if candidate.is_absolute() else base / candidate
    resolved = target.resolve(strict=must_exist)
    if resolved != base and base not in resolved.parents:
        raise ValueError(f"path escapes allowed directory {base}: {candidate}")
    if is_sensitive_path(resolved):
        raise ValueError(f"access to sensitive file is denied: {resolved.name}")
    return resolved


def load_eval_texts(eval_cases_path: Path) -> set[str]:
    if not eval_cases_path.is_file():
        return set()
    cases = json.loads(eval_cases_path.read_text(encoding="utf-8"))
    if not isinstance(cases, list):
        raise ValueError("eval cases file must contain a JSON list")
    return {
        normalize_for_overlap(case["text"])
        for case in cases
        if isinstance(case, dict) and isinstance(case.get("text"), str)
    }


def _extract_audit_texts(path: Path) -> list[str]:
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"input file exceeds {MAX_FILE_BYTES} bytes: {path}")
    texts: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict) or event.get("event") != "run_started":
            continue
        prompt = event.get("prompt")
        if isinstance(prompt, str) and prompt.strip():
            texts.append(prompt)
    return texts


def _extract_file_texts(path: Path) -> list[str]:
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"input file exceeds {MAX_FILE_BYTES} bytes: {path}")
    content = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".jsonl":
        extracted: list[str] = []
        for line in content.splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if isinstance(row, dict) and isinstance(row.get("text"), str):
                extracted.append(row["text"])
        return extracted
    return [part.strip() for part in content.splitlines() if part.strip()]


def collect_inputs(source: str, inputs: list[Path], allowed_dir: Path) -> list[Path]:
    if not inputs:
        if source != "audit":
            raise ValueError("--input is required when --source=files")
        if not allowed_dir.is_dir():
            return []
        return sorted(p for p in allowed_dir.glob("*.jsonl") if p.is_file())
    resolved = [resolve_under_dir(item, allowed_dir, must_exist=True) for item in inputs]
    for path in resolved:
        if not path.is_file():
            raise ValueError(f"input must be a file: {path}")
    return resolved


@dataclass(frozen=True)
class ExportLimits:
    min_chars: int = DEFAULT_MIN_CHARS
    max_chars: int = DEFAULT_MAX_CHARS
    max_records: int = DEFAULT_MAX_RECORDS


def build_records(
    paths: list[Path],
    *,
    source: str,
    eval_texts: set[str],
    limits: ExportLimits,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    stats = {"skipped_short": 0, "skipped_eval_overlap": 0, "skipped_duplicate": 0}

    for path in paths:
        raw_texts = _extract_audit_texts(path) if source == "audit" else _extract_file_texts(path)
        for raw in raw_texts:
            cleaned = redact_text(raw).strip()[: limits.max_chars]
            if len(cleaned) < limits.min_chars:
                stats["skipped_short"] += 1
                continue
            normalized = normalize_for_overlap(cleaned)
            if normalized in eval_texts:
                stats["skipped_eval_overlap"] += 1
                continue
            if normalized in seen:
                stats["skipped_duplicate"] += 1
                continue
            seen.add(normalized)
            digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]
            records.append(
                {
                    "id": f"{source}-{digest}",
                    "text": cleaned,
                    "source": source,
                    "redacted": True,
                }
            )
            if len(records) >= limits.max_records:
                return records, stats
    return records, stats


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--opt-in",
        action="store_true",
        help="Required explicit confirmation to export redacted training candidates",
    )
    parser.add_argument("--source", choices=("audit", "files"), default="audit")
    parser.add_argument("--input", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--eval-cases", type=Path, default=DEFAULT_EVAL_CASES)
    parser.add_argument("--workspace-dir", type=Path, default=DEFAULT_WORKSPACE)
    parser.add_argument("--audit-dir", type=Path, default=DEFAULT_AUDIT_DIR)
    parser.add_argument("--min-chars", type=int, default=DEFAULT_MIN_CHARS)
    parser.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS)
    parser.add_argument("--max-records", type=int, default=DEFAULT_MAX_RECORDS)
    parser.add_argument("--force", action="store_true", help="Allow overwriting an existing output")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.opt_in:
        print("Opt-in required: pass --opt-in to prepare redacted NLP dataset candidates.")
        return 0
    if args.min_chars <= 0 or args.max_chars < args.min_chars or args.max_records <= 0:
        raise ValueError("char and record limits must be positive with max_chars >= min_chars")

    output_path = resolve_under_dir(args.output, args.workspace_dir, must_exist=False)
    if output_path.exists() and not args.force:
        raise ValueError(f"output already exists (pass --force to overwrite): {output_path}")

    allowed_input_dir = args.audit_dir if args.source == "audit" else args.workspace_dir
    input_paths = collect_inputs(args.source, args.input, allowed_input_dir)
    eval_texts = load_eval_texts(args.eval_cases)
    records, stats = build_records(
        input_paths,
        source=args.source,
        eval_texts=eval_texts,
        limits=ExportLimits(
            min_chars=args.min_chars,
            max_chars=args.max_chars,
            max_records=args.max_records,
        ),
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(record, ensure_ascii=False) for record in records]
    output_path.write_text(("\n".join(lines) + "\n") if lines else "", encoding="utf-8")

    summary = {"written": len(records), "output": str(output_path), **stats}
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
