#!/usr/bin/env python3
"""Measure retrieval of verified run memory against fixed recall cases."""

import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEMORY_DIR = ROOT / "eval" / "memory"
MIN_MEMORY_RATE = 0.75


def load_rag():
    spec = importlib.util.spec_from_file_location("rag_ops", ROOT / "mcp" / "rag_ops.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    os.environ.setdefault("OLLAMA_URL", "http://localhost:11434")
    cases = json.loads((MEMORY_DIR / "cases.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["RAG_SOURCES"] = str(MEMORY_DIR / "docs")
        os.environ["RAG_DB"] = str(Path(tmp) / "memory.db")
        rag = load_rag()
        print(rag.index_sources())
        conn = rag._db()
        hits = 0
        for case in cases:
            qvec = rag.embed([case["query"]])[0]
            ranked = rag.search_index(
                conn,
                qvec,
                3,
                query=case["query"],
                hybrid_weight=0.3,
            )
            found = [Path(path).name for _, path, _, _ in ranked]
            relevant = any(
                case["relevant"].casefold() in text.casefold()
                for _, _, _, text in ranked
            )
            ok = case["expected"] in found and relevant
            hits += ok
            print(f"{'PASS' if ok else 'FAIL'} {case['query']!r} -> {found}")
        conn.close()
    rate = hits / len(cases)
    print(f"memory recall/relevance: {hits}/{len(cases)} = {rate:.0%}")
    return 0 if rate >= MIN_MEMORY_RATE else 1


if __name__ == "__main__":
    sys.exit(main())
