# TODO

Next steps, best fit first. Check items off as they land.

## Topic coverage

- [ ] **NLP**: sentiment / text-classification tool; consider LoRA fine-tuning only if
  prompts and RAG do not meet a clearly measured need.
  - [ ] Try PEFT only if evaluation shows a measured need; Kaggle is an optional hosted GPU.
  - [ ] Keep any training data redacted and opt-in.

## Agent frameworks and observability

- [ ] Reassess LangGraph if the agent needs durable, resumable workflows or human approval
  steps; current plan/execute flow does not require it.
- [ ] Reassess LangChain only if its integrations provide clear value over the existing
  tools, routing, and agent loop; avoid adding it to the core without a concrete need.

## What next

- [ ] **NLP**: compare a prompt-based baseline and an off-the-shelf classifier on the
  sentiment set; report macro-F1 and per-class results before considering fine-tuning.
  - Prompt baseline (`qwen3:8b`): 24/24 accuracy; macro-F1 1.00; each class F1 1.00.
  - Classifier run remains outstanding. Transformers, PyTorch, and model weights are not
    installed or cached in this environment.
