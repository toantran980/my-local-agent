# AGENTS.md

Context for AI agents working in this repo. Human-facing docs live in
[README.md](README.md), [QUICKSTART.md](QUICKSTART.md), [PROJECTS.md](PROJECTS.md),
and focused guides under [`docs/`](docs/).

## What this is

Self-hosted local AI agent stack on an NVIDIA RTX 5080 (16GB) via WSL2 + Docker
Desktop. Ollama for inference, Open WebUI for chat, an MCP bridge for tools, and
a nightly triage job.

## Layout

| Path | Contents |
| --- | --- |
| `agent_cli.py` | Terminal agent entry point: `ask` / `plan` / `agent` modes; re-exports the `agent/` package |
| `agent/` | Stdlib-only implementation: `config`, `ollama` (HTTP), `tools`, `loop`, `planning`, `routing`, `history`, `cache`, `memory`, `audit`, `output`, `prompts`, `cli` |
| `mcp/local_ops.py` | MCP server: git, GPU, system, eval introspection |
| `mcp/projects_ops.py` | MCP server: read-only project file access |
| `mcp/rag_ops.py` | MCP server: local RAG (Ollama embeddings + SQLite index) |
| `mcp/vision_ops.py` | MCP server: allowlisted read-only image question answering |
| `mcp/audio_ops.py` | MCP server: workspace-confined audio transcription and Piper TTS |
| `mcp/nlp_ops.py` | MCP server: local sentiment, text, and workspace file classification |
| `mcpo/` | MCP→OpenAPI bridge image + `config.json` (8 servers) |
| `scripts/` | smoke test, eval harness, nightly triage, cron, audit viewer |
| `eval/` | Tool-use (`cases/`), `fixtures/`, `rag/`, `vision/`, `memory/`, `nlp/`, `generative/`, `history.jsonl` |
| `tests/` | pytest suite for the agent CLI and MCP servers |
| `reports/` | Nightly triage output, `YYYY-MM-DD.md` (gitignored); mounted read-only into `mcpo` at `/data/reports` |
| `.agent/audit/` | Per-run JSONL audit trail (gitignored) |
| `workspace/` | Agent file sandbox, the only writable MCP mount |
| `docs/` | Configuration, RAG, vision, audio, NLP, generative AI, HPC benchmark, and framework guides |

## Commands

```bash
make up / down / ps / logs      # stack lifecycle
make smoke                      # health check: ollama, mcpo, GPU residency, agent_cli
make gpu                        # model VRAM residency
make eval                       # 7-case eval suite + summary
make eval-history               # pass-rate trend
make eval-rag                   # retrieval hit@1 for rag_ops
make eval-vision / eval-nlp / eval-memory / eval-story / eval-tool-use
make benchmark-hpc              # tokens/sec and VRAM across qwen3 4b/8b/14b
make comfyui-generate           # opt-in local ComfyUI workflow runner
make cron-install / cron-run    # nightly triage
make agent-ask 'question'       # read-only
make agent-apply 'task'         # writes under --repo

bash scripts/smoke-test.sh      # same checks without make
python3 -m pytest -q tests      # unit tests
ruff check . && shellcheck scripts/*.sh    # what CI runs
```

Direct equivalents: `ollama ps` for GPU residency and `ollama pull qwen3:8b` to
fetch a model (prefix with `docker exec local_ollama` only when using the
opt-in Ollama container).

## Environment

`OLLAMA_URL` (default `http://localhost:11434`), `AGENT_MODEL` and
`NIGHTLY_MODEL` (default `qwen3:8b`), `CRON_HOUR` / `CRON_MIN` (17 / 0),
`DRAFT_PR` and `GH_REPO` for draft PRs, `ADMIN_USER` / `ADMIN_PASSWORD` for the
auth proxy. `AGENT_MEMORY=0` disables run memory (`AGENT_MEMORY_DIR` relocates it),
`RAG_URL` points the CLI and nightly job at mcpo's `rag_ops`, `HYBRID_WEIGHT` tunes
retrieval (0 = vector only), and `QUERY_REWRITE=1` optionally rewrites search queries.
`agent_cli.py --auto-route` opts into easy/hard local model routing; interactive
history is summarized above `AGENT_HISTORY_TOKEN_BUDGET` (default 5000 estimated tokens).
`AGENT_SEMANTIC_CACHE=1` opts into the local tool-free Ask cache.
`python3 agent_cli.py agent --plan-first --split-models` uses `AGENT_PLANNER_MODEL` and
`AGENT_EXECUTOR_MODEL`; unavailable models visibly fall back to `--model`.
Nightly telemetry and anomaly notes are written under gitignored `reports/`.
See [docs/CONFIGURATION.md](docs/CONFIGURATION.md) for the full environment table
and [docs/RAG.md](docs/RAG.md) for retrieval settings. See [docs/VISION.md](docs/VISION.md)
for image access and model configuration.

## Constraints

Do not violate these — they are enforced in code:

- Services bind to `127.0.0.1` only. Ollama's API has no auth.
- `agent_cli.py` writes only under `--repo`, and only with `--apply`.
- Max 10 tool steps per run (`MAX_TOOL_STEPS` in `agent/config.py`).
- 32KB text read cap (`MAX_FILE_BYTES`); 1MB write cap. `vision_ops` separately
  allows images only under `VISION_IMAGE_DIRS` (default `/workspace`), up to
  10 MiB by default.
- Sensitive paths (`.env`, keys, certs) are blocked from read and write.
- Credentials are redacted before anything is written to the audit log.
- `projects_ops` is read-only; `/projects`, `/configs`, `/logs` mount `:ro`.
- `rag_ops` never writes to sources; it only writes its index to `/workspace/.rag`
  and skips sensitive files.
- `vision_ops` reads only allowlisted image files and sends their contents to
  the configured Ollama endpoint; use a trusted local endpoint for private images.
- `audio_ops` reads audio only inside `AUDIO_DIRS` (default `/workspace`, 25 MiB cap)
  and writes new `.wav` files only inside `AUDIO_DIRS` (50 MiB cap, no overwrites).
- `nlp_ops` redacts common credential patterns before inference, caps text length
  at `NLP_MAX_TEXT_CHARS` (default 8000), and reads files only under `NLP_TEXT_DIRS`
  (default `/workspace`, 32KB cap, sensitive files blocked).
- `scripts/comfyui-generate.py` accepts only HTTP loopback endpoints and writes
  generated images only under `workspace/generated-images/` (20 MiB / 16-image caps).
- Agent memory (`workspace/memory/`) is redacted and stores only test-verified Agent
  runs; keep it inside `workspace/`, the only writable sandbox. The semantic answer
  cache is also local and redacted, under `workspace/.agent/`.
- `mcpo/Dockerfile` pins `fastapi<0.142`; newer FastAPI breaks mcpo 0.0.20 at startup.

## VRAM (16GB card)

`qwen3:8b` ~7GB at 16k context (default), `qwen3:14b` ~11GB and fits, 30B does
not. Weights + KV + 1GB headroom must stay under ~14.5GB.
`OLLAMA_CONTEXT_LENGTH=16384` is the compose default and the KV ceiling.

## Conventions

- `ruff` with `line-length = 100`, `target-version = "py314"`, double quotes.
- `agent_cli.py` and the `agent/` package are deliberately dependency-free (stdlib
  `urllib` only). Do not add third-party imports to them. New logic goes in the
  matching `agent/` module; keep `agent_cli.py` a thin re-export shim.
- Tests patch names in the module that *uses* them (e.g. `agent.loop.post`), not the shim.
- `scripts/nightly-triage.py` is stdlib-only for the same reason.
- Eval cases are cwd-independent: fixture contents are inlined into the prompt.
- The eval harness talks to Ollama directly rather than shelling out to
  `opencode run`, because the `opencode` on PATH here is the Desktop app binary
  and emits no stdout when headless.
