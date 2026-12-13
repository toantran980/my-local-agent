# Local Ollama benchmark

`scripts/benchmark-ollama.py` measures generation speed and sampled NVIDIA GPU
memory for local Ollama models. It defaults to `qwen3:4b`, `qwen3:8b`, and
`qwen3:14b`, with a 16,384-token context, one warm-up generation, and 128 measured
tokens. Models must already be present in Ollama; the script never downloads them.

Run it with:

```bash
python3 scripts/benchmark-ollama.py
python3 scripts/benchmark-ollama.py --models qwen3:8b --context 8192 --tokens 256
```

The default output is `reports/ollama-benchmarks.jsonl`. Each appended JSON record
includes timestamp, model, detected GPU and memory, context, warm-up configuration,
generated token count, generation and wall durations, tokens per second, and sampled
peak device memory. GPU memory is sampled with `nvidia-smi` during generation and
includes other GPU processes; records use `null` when `nvidia-smi` is unavailable.
For comparisons, keep the prompt, context, warm-up, requested token count, and GPU
workload consistent. Ollama may stop before the requested token count if generation
ends naturally, so use the recorded generated count when interpreting throughput.
