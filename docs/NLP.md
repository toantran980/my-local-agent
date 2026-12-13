# NLP tools & evaluation

## `nlp_ops` MCP server

The `nlp_ops` MCP server ([`mcp/nlp_ops.py`](../mcp/nlp_ops.py)) exposes three
local classification tools through `mcpo`:

- `classify_sentiment(text, backend=None)` — classifies text into `negative`,
  `neutral`, or `positive`.
- `classify_text(text, labels, multi_label=False, backend=None)` — zero-shot
  classification against caller-supplied candidate labels (single-label or
  multi-label).
- `classify_file(file_path, labels=None, multi_label=False, backend=None)` —
  read-only classification of an allowed text file under `NLP_TEXT_DIRS`
  (default `/workspace`).

By default (`NLP_BACKEND=ollama`), `nlp_ops` calls the local `OLLAMA_URL`
endpoint using `NLP_MODEL` (default `qwen3:8b`) with constrained JSON-schema
output and prompt-injection framing. Common credential formats (`api_key`,
`token`, `secret`, `password`, `Bearer` tokens) are redacted before inference.
File reads resolve symlinks, block sensitive files (`.env`, keys, certs), and
enforce `NLP_MAX_FILE_BYTES` (default `32000`) and `NLP_MAX_TEXT_CHARS`
(default `8000`). Setting `NLP_BACKEND=transformers` (or passing
`backend="transformers"`) uses an optional locally installed `transformers`
pipeline instead.

## Evaluation set

[`eval/nlp/sentiment-cases.json`](../eval/nlp/sentiment-cases.json) is a small,
hand-authored evaluation set for three-way sentiment classification. It contains
eight positive, eight negative, and eight neutral examples, including product
feedback and factual/status text.

The examples are evaluation data, not training data. Keep this fixed set separate
from any tuning examples to avoid measuring on data the model has already seen.
Before selecting a classifier or trying LoRA, compare a prompt-based baseline and
an off-the-shelf classifier on this set, report macro-F1 and per-class results, and
review ambiguous or incorrect labels. This small set is a smoke-test benchmark, not
a claim of broad domain coverage.

Run the comparison from the repository root:

```bash
python3 scripts/eval-nlp.py --mode prompt
python3 scripts/eval-nlp.py --mode classifier
python3 scripts/eval-nlp.py --mode both --output reports/sentiment-eval.json
```

Prompt mode uses `AGENT_MODEL` and `OLLAMA_URL` (or their command-line overrides)
and requires the local Ollama service. Classifier mode loads the pretrained
`cardiffnlp/twitter-roberta-base-sentiment-latest` model through Hugging Face
Transformers; install `transformers` and `torch` in a separate experiment environment.
The first run may download model files. Results include accuracy, macro-F1, per-class
precision/recall/F1, support, and confusion counts. The script does not train models,
read training data, or upload the fixed evaluation cases.

## Opt-in redacted dataset preparation

Fine-tuning (LoRA/PEFT) stays deferred unless a benchmark shows a measured gap
that prompts and RAG cannot meet. If you ever collect candidate examples for a
separate experiment, keep them opt-in and redacted with:

```bash
python3 scripts/prepare-nlp-dataset.py --opt-in --source audit
```

Without `--opt-in`, the script exits without reading or writing data. When
enabled, it redacts credentials, tokens, emails, and user home paths, excludes
any text matching `eval/nlp/sentiment-cases.json`, blocks sensitive files, and
writes JSONL only under `workspace/`.

## Current baseline

On 2026-12-12, `qwen3:8b` prompt mode classified all 24 fixed cases correctly:
accuracy 1.00, macro-F1 1.00, and F1 1.00 for negative, neutral, and positive. This
small hand-authored set is not independent evidence of broad performance. The
off-the-shelf classifier has not yet been run because Transformers, PyTorch, and its
model weights were not installed or cached in the evaluation environment.
