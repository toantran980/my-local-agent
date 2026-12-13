# NLP evaluation set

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

## Current baseline

On 2026-12-12, `qwen3:8b` prompt mode classified all 24 fixed cases correctly:
accuracy 1.00, macro-F1 1.00, and F1 1.00 for negative, neutral, and positive. This
small hand-authored set is not independent evidence of broad performance. The
off-the-shelf classifier has not yet been run because Transformers, PyTorch, and its
model weights were not installed or cached in the evaluation environment.
