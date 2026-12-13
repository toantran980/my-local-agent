"""Benchmark local Ollama generation speed and sampled NVIDIA VRAM use.

Each measured run is appended as one JSON object to a JSONL results file.
Models must already be available in Ollama; no model is pulled automatically.
"""

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODELS = ("qwen3:4b", "qwen3:8b", "qwen3:14b")
DEFAULT_RESULTS = ROOT / "reports" / "ollama-benchmarks.jsonl"
DEFAULT_PROMPT = "Explain in a short paragraph how a hash table provides fast lookups."
GPU_FIELDS = 3


def gpu_snapshot() -> list[dict[str, Any]] | None:
    """Read NVIDIA device names and current/total memory, if nvidia-smi is present."""
    query = "name,memory.total,memory.used"
    try:
        result = subprocess.run(
            ["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits"],
            capture_output=True,
            check=True,
            text=True,
            timeout=5,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return None
    devices = []
    for line in result.stdout.splitlines():
        fields = [field.strip() for field in line.split(",")]
        if len(fields) != GPU_FIELDS:
            continue
        try:
            devices.append({"name": fields[0], "memory_total_mib": int(fields[1]),
                            "memory_used_mib": int(fields[2])})
        except ValueError:
            continue
    return devices


class GPUSampler:
    """Sample GPU memory while a generation request is running."""

    def __init__(self, interval: float = 0.5):
        self.interval = interval
        self.samples: list[list[dict[str, Any]]] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._sample, daemon=True)

    def _sample(self) -> None:
        while not self._stop.is_set():
            snapshot = gpu_snapshot()
            if snapshot is not None:
                self.samples.append(snapshot)
            self._stop.wait(self.interval)

    def __enter__(self) -> GPUSampler:
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join(timeout=6)
        final = gpu_snapshot()
        if final is not None:
            self.samples.append(final)

    def peak_memory(self) -> list[dict[str, Any]] | None:
        if not self.samples:
            return None
        device_count = max(map(len, self.samples))
        peaks = []
        for index in range(device_count):
            entries = [sample[index] for sample in self.samples if len(sample) > index]
            if entries:
                peaks.append({
                    "name": entries[-1]["name"],
                    "peak_memory_used_mib": max(row["memory_used_mib"] for row in entries),
                    "memory_total_mib": entries[-1]["memory_total_mib"],
                })
        return peaks


def generate(model: str, prompt: str, url: str, context: int, tokens: int) -> dict[str, Any]:
    """Call Ollama's non-streaming generation endpoint and return its metrics."""
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False,
                          "options": {"num_ctx": context, "num_predict": tokens,
                                      "temperature": 0}}).encode("utf-8")
    request = urllib.request.Request(url.rstrip("/") + "/api/generate", data=payload,
                                     headers={"Content-Type": "application/json"})
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=1800) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Ollama request failed for {model}: {exc}") from exc
    wall_seconds = time.perf_counter() - started
    eval_count = result.get("eval_count")
    eval_duration_ns = result.get("eval_duration")
    if not isinstance(eval_count, int) or not isinstance(eval_duration_ns, (int, float)):
        raise RuntimeError(f"Ollama response for {model} did not include generation metrics")
    eval_seconds = eval_duration_ns / 1_000_000_000
    return {"wall_seconds": wall_seconds, "generation_seconds": eval_seconds,
            "generated_tokens": eval_count,
            "tokens_per_second": eval_count / eval_seconds if eval_seconds > 0 else None,
            "prompt_tokens": result.get("prompt_eval_count"),
            "response_characters": len(result.get("response", ""))}


def benchmark_one(model: str, args: argparse.Namespace) -> dict[str, Any]:
    """Warm one model and measure a generation while sampling GPU memory."""
    for _ in range(args.warmup):
        generate(model, args.prompt, args.ollama_url, args.context, args.warmup_tokens)
    with GPUSampler() as sampler:
        metrics = generate(model, args.prompt, args.ollama_url, args.context, args.tokens)
    return {"timestamp": dt.datetime.now(dt.UTC).isoformat(), "model": model,
            "hardware": gpu_snapshot(), "context_length": args.context,
            "warmup_runs": args.warmup, "warmup_tokens": args.warmup_tokens,
            "requested_tokens": args.tokens, "metrics": metrics,
            "gpu_peak": sampler.peak_memory(), "gpu_metric_note":
            "Peak device memory used sampled during generation; includes other GPU processes."}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS)
    parser.add_argument("--ollama-url", default=os.environ.get("OLLAMA_URL", "http://localhost:11434"))
    parser.add_argument("--context", type=int, default=16384)
    parser.add_argument("--tokens", type=int, default=128)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--warmup-tokens", type=int, default=16)
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--output", type=Path, default=DEFAULT_RESULTS)
    args = parser.parse_args()
    if args.context < 1 or args.tokens < 1 or args.warmup < 0 or args.warmup_tokens < 1:
        parser.error(
            "context, tokens, and warmup tokens must be positive; warmup cannot be negative"
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    try:
        for model in args.models:
            record = benchmark_one(model, args)
            rendered = json.dumps(record, ensure_ascii=False)
            with args.output.open("a", encoding="utf-8") as handle:
                handle.write(rendered + "\n")
            print(json.dumps(record, indent=2, ensure_ascii=False))
    except (OSError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
