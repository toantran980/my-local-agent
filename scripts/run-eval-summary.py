#!/usr/bin/env python3
"""Run the agent and RAG evals and print a README-ready Markdown summary.

Usage: python3 scripts/run-eval-summary.py [model]

Requires the same local Ollama endpoint/models as scripts/run-eval.sh and
scripts/eval-rag.py. Latency is average suite wall time per case, not model
token latency. All implementation uses the Python standard library.
"""

import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(command: list[str], *, env: dict[str, str]) -> tuple[str, float]:
    start = time.perf_counter()
    result = subprocess.run(
        command, cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, check=False,
    )
    return result.stdout, time.perf_counter() - start


def main() -> int:
    model = sys.argv[1] if len(sys.argv) > 1 else "ollama/qwen3:8b"
    env = os.environ.copy()

    tool_output, tool_seconds = run(["bash", "scripts/run-eval.sh", model], env=env)
    print(tool_output, end="" if tool_output.endswith("\n") else "\n")
    match = re.search(r"RESULT:\s*(\d+)/(\d+) passed", tool_output)
    if not match:
        print("Could not read agent eval result; see output above.", file=sys.stderr)
        return 1
    tool_pass, tool_total = map(int, match.groups())

    rag_output, rag_seconds = run([sys.executable, "scripts/eval-rag.py"], env=env)
    print(rag_output, end="" if rag_output.endswith("\n") else "\n")
    rag_match = re.search(r"hit@\d+ hybrid:\s*(\d+)/(\d+)\s*=\s*([\d.]+)%", rag_output)
    if not rag_match:
        print("Could not read RAG eval result; see output above.", file=sys.stderr)
        return 1
    rag_pass, rag_total = map(int, rag_match.groups()[:2])
    rag_rate = rag_match.group(3)

    print("\n| Evaluation | Result | Pass rate | Average wall time / case |")
    print("| --- | ---: | ---: | ---: |")
    print(f"| Agent tool-use prompts ({model}) | {tool_pass}/{tool_total} | "
          f"{tool_pass / tool_total:.0%} | {tool_seconds / tool_total:.2f}s |")
    print(f"| RAG hybrid hit@1 | {rag_pass}/{rag_total} | {rag_rate} | "
          f"{rag_seconds / rag_total:.2f}s |")
    print("\n*Latency is total suite wall time divided by case count; it includes local "
          "model startup and retrieval setup where applicable.*")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
