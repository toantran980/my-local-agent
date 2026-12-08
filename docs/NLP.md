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
