# TODO

Next steps, best fit first. Check items off as they land.

## Topic coverage

- [ ] **NLP**: sentiment / text-classification tool; consider LoRA fine-tuning only if
  prompts and RAG do not meet a clearly measured need.
  - [x] Define a balanced, fixed sentiment evaluation set before selecting a classifier
    or fine-tuning data.
  - [ ] Use Hugging Face Transformers/PEFT for experiments; Kaggle is an optional hosted GPU.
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

## Retrieval and LLM quality

- [x] Expand the fixed RAG test set and compare chunking, embedding models, hybrid search,
  query rewriting, and reranking; keep SQLite unless corpus-size or latency benchmarks
  show a vector database is needed.
  - Expanded the fixed set to 42 cases. Live hybrid hit@1 passed at 36/42 (86%) against
    the 80% gate. Added opt-in chunk-size, overlap, and embedding-model sweeps.
- [x] Add retrieval and generation latency breakdowns; report tail latency as well as
  average wall time.
  - Agent audit events now record model and tool durations plus total run latency.
    RAG evaluation reports average/p95 retrieval latency, and eval history stores
    per-case timing for average/p95 generation-wall-time summaries.
- [x] Calibrate the local LLM-as-judge against human-reviewed examples; treat its scores
  as diagnostic, not as proof or the only quality gate.
  - Added 8 fixed human-reviewed cases. With `qwen3:8b`, tool-choice MAE was 0.75,
    efficiency MAE 0.38, and completion MAE 1.50; exact agreement was 38%, 75%, and
    25% respectively. Completion is currently too weak to use as a proof gate.
- [x] Evaluate whether verified run memory is useful across separate sessions; measure
  recall and relevance before adding automatic memory retrieval.
  - Added a 4-case fixed memory benchmark. Live hybrid retrieval recalled all
    relevant verified entries and excluded the distractor as the top match: 4/4 (100%).
  - Memory remains opt-in and verified-only. Automatic prompt injection is deferred;
    agents can retrieve it through semantic_search and must cite actual tool evidence.

## What next

- [ ] **NLP**: compare a prompt-based baseline and an off-the-shelf classifier on the
  sentiment set; report macro-F1 and per-class results before considering fine-tuning.
