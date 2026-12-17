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
12 positive, 12 negative, and 12 neutral examples, including product feedback,
factual/status text, and harder mixed/negated cases (for example “not bad at all”,
sarcastic praise, and mixed “looks good but fails” reports).

[`eval/nlp/classify-text-cases.json`](../eval/nlp/classify-text-cases.json) is a small
fixed evaluation set for `classify_text`-style zero-shot/topic classification. It
includes 15 single-label cases and 12 multi-label cases (support-style labels:
`billing`, `technical_support`, `account_access`), covering clear single-intent requests
and harder mixed/ambiguous multi-intent requests.

The examples are evaluation data, not training data. Keep these fixed sets separate
from any tuning examples to avoid measuring on data the model has already seen.
Before selecting a classifier or trying LoRA, compare a prompt-based baseline and
an off-the-shelf classifier on the sentiment set, report macro-F1 and per-class results,
and review ambiguous or incorrect labels. These small sets are smoke-test benchmarks,
not a claim of broad domain coverage.

Run the comparison from the repository root:

```bash
python3 scripts/eval-nlp.py --mode prompt
python3 scripts/eval-nlp.py --mode heuristic
python3 scripts/eval-nlp.py --mode classifier
python3 scripts/eval-nlp.py --mode both --output reports/sentiment-eval.json
python3 scripts/eval-nlp.py --mode all --output reports/sentiment-eval.json
```

For the `classify_text` topic/zero-shot eval set:

```bash
python3 scripts/eval-classify-text.py --mode prompt --output reports/classify-text-eval-prompt.json
python3 scripts/eval-classify-text.py --mode prompt --describe-labels --output reports/classify-text-eval-prompt-described.json
python3 scripts/eval-classify-text.py --mode classifier --output reports/classify-text-eval-classifier.json
python3 scripts/eval-classify-text.py --mode all --output reports/classify-text-eval-all.json
```

Prompt mode uses `AGENT_MODEL` and `OLLAMA_URL` (or their command-line overrides)
and requires the local Ollama service. Classifier mode loads the pretrained
`cardiffnlp/twitter-roberta-base-sentiment-latest` model through Hugging Face
Transformers; install `transformers` and `torch` in a separate experiment environment.
The first run may download model files. Heuristic mode is a dependency-free lexical
sanity baseline (useful for quick local checks; not a substitute for model evaluation).
`--mode all` runs prompt + heuristic and records a classifier error payload when
Transformers is unavailable instead of aborting the whole run.

Results include accuracy, macro-F1, per-class precision/recall/F1, support, and
confusion counts. The script does not train models, read training data, or upload the
fixed evaluation cases.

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

On 2026-12-12, `qwen3:8b` prompt mode classified the original 24 fixed cases correctly:
accuracy 1.00, macro-F1 1.00, and F1 1.00 for negative, neutral, and positive.

The set was expanded to 36 cases with harder mixed/negated examples. On the expanded
set (2026-12-16, `qwen3:8b`, `scripts/eval-nlp.py --mode prompt`), the prompt baseline
scored 36/36: accuracy 1.00, macro-F1 1.00, F1 1.00 per class. The dependency-free
heuristic baseline (`--mode heuristic`) scores 29/36 (accuracy 0.806, macro-F1 0.810),
confirming the harder cases discriminate beyond simple keyword baselines.

The off-the-shelf Transformers classifier
(`cardiffnlp/twitter-roberta-base-sentiment-latest`, local Transformers pipeline) scored
35/36 on the same expanded set (accuracy 0.972, macro-F1 0.972), with one miss
(`neutral-11` predicted negative). Because the prompt baseline shows no measured gap
favoring fine-tuning on this fixed set, LoRA/PEFT remains deferred.

For `classify_text` topic/zero-shot (2026-12-16, expanded 27-case set): prompt baseline
(`qwen3:8b`, default prompt) scored single-label 13/15 accuracy (0.867), macro-F1 0.861,
and multi-label exact match 0.917, macro-F1 0.974, micro-F1 0.978 (misses:
`single-account-04/05` predicted `technical_support`; `multi-04` missing
`account_access`). Prompt with label descriptions (`--describe-labels`) improved to
single-label 15/15 (1.00/1.00) with the same multi-label result (exact match 0.917).

Local Transformers zero-shot baseline (`facebook/bart-large-mnli`, multi-label threshold
0.5) scored single-label 13/15 (0.867, macro-F1 0.867) and multi-label exact match
0.417, macro-F1 0.855, micro-F1 0.852. This suggests prompt+schema is stronger than the
default MNLI zero-shot thresholding on this small support-intent set; LoRA/fine-tuning is
still not justified without a harder real-domain labeled eval showing a persistent gap.
