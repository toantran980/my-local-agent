# TODO

Next steps, best fit first. Check items off as they land.

## Topic coverage

- [ ] **NLP**: sentiment / text-classification tool; consider LoRA fine-tuning only if
  prompts and RAG do not meet a clearly measured need.
  - [X] Define a balanced, fixed sentiment evaluation set before selecting a classifier
    or fine-tuning data.
  - [x] Add an off-the-shelf Hugging Face Transformers classifier experiment runner.
  - [ ] Try PEFT only if evaluation shows a measured need; Kaggle is an optional hosted GPU.
  - [ ] Keep any training data redacted and opt-in.
- [ ] **generative AI**: local image generation (Stable Diffusion / ComfyUI) tool and a
  story-generation mode.
  - [ ] Prototype a local ComfyUI integration with generated files confined to the workspace.
  - [ ] Add an opt-in story-generation mode with bounded output and a regression prompt set.
- [ ] **HPC**: benchmark script for tokens/sec and VRAM across `qwen3` 4b / 8b / 14b.
  - [ ] Record model, hardware, context length, warm-up, tokens/sec, and peak VRAM per run.
  - [ ] Save machine-readable results so runs can be compared over time.

## Agent frameworks and observability

- [ ] Add per-run model/tool latency and failure metrics to local audit logs; use these
  measurements to decide whether dashboards or Langfuse are warranted.
- [ ] Reassess LangGraph if the agent needs durable, resumable workflows or human approval
  steps; current plan/execute flow does not require it.
- [ ] Reassess LangChain only if its integrations provide clear value over the existing
  tools, routing, and agent loop; avoid adding it to the core without a concrete need.

## What next

- [ ] **NLP**: compare a prompt-based baseline and an off-the-shelf classifier on the
  sentiment set; report macro-F1 and per-class results before considering fine-tuning.
  - The comparison runner is implemented in `scripts/eval-nlp.py`; this stays open until
    both models have been run and their results reviewed.
