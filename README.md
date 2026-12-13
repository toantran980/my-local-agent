# my-local-agent

> Local-first AI agent stack pairing a dependency-free terminal coding agent with Ollama, 8 MCP tool servers via `mcpo`, SQLite hybrid RAG, and reproducible evals on a Windows/WSL2 workstation.

[Architecture](#architecture) · [Components](#engineering-overview) · [Security & Limits](#security--reliability-design) · [Benchmarks & Evals](#benchmarks--evals) · [Getting Started](#getting-started) · [Docs](#documentation)

---

## Architecture

```mermaid
%%{init: {"theme": "base", "themeVariables": {"darkMode": true, "background": "#0f172a", "primaryTextColor": "#f8fafc", "lineColor": "#94a3b8", "textColor": "#f8fafc", "edgeLabelBackground": "#1e293b", "clusterBkg": "#111827", "clusterBorder": "#475569"}}}%%
flowchart LR
    subgraph Boundary["Localhost Boundary (127.0.0.1)"]
        subgraph Clients["Clients"]
            CLI["agent_cli.py<br/>Ask · Plan · Agent"]
            WEB["Open WebUI :3000<br/>optional profile"]
            AUTH["Caddy auth_proxy :8443<br/>optional TLS / basic auth"]
        end

        subgraph Bridge["MCP Bridge (WSL2 / Docker · :8000)"]
            MCPO["mcpo<br/>MCP to OpenAPI bridge"]
            CORE_OPS["Core MCP<br/>local_ops · projects_ops<br/>filesystem · fetch"]
            AI_OPS["Domain MCP<br/>rag_ops · vision_ops<br/>audio_ops · nlp_ops"]
        end

        subgraph Inference["Local Inference"]
            OLLAMA["Ollama :11434<br/>host default or container"]
            VLLM["vLLM :8001<br/>optional profile"]
            COMFY["ComfyUI :8188<br/>optional local server"]
        end

        subgraph Storage["Bounded Storage & Audit"]
            WORK[("workspace/<br/>writable sandbox")]
            REPO[("repo / projects / configs / logs<br/>read-only mounts")]
            AUDIT[(".agent/audit/<br/>redacted JSONL")]
        end
    end

    CLI -->|"chat / plan / route"| OLLAMA
    CLI -.->|"OpenAI-compatible"| VLLM
    CLI -->|"semantic_search"| MCPO
    CLI -->|"--apply writes"| REPO
    CLI -->|"events"| AUDIT

    AUTH -.-> WEB
    WEB -.->|"chat"| OLLAMA
    WEB -.->|"OpenAPI tools"| MCPO

    MCPO -->|"stdio"| CORE_OPS
    MCPO -->|"stdio"| AI_OPS

    CORE_OPS -->|"RO"| REPO
    CORE_OPS -->|"RW sandbox"| WORK
    AI_OPS -->|"RO allowlist + .rag"| WORK
    AI_OPS -->|"RO sources"| REPO
    AI_OPS -->|"embed / vision / classify"| OLLAMA
    COMFY -.->|"scripts/comfyui-generate.py"| WORK

    classDef boundary fill:#0f172a,stroke:#64748b,stroke-width:2px,color:#f8fafc
    classDef group fill:#1e293b,stroke:#475569,stroke-width:1.5px,color:#e2e8f0
    classDef nodeCore fill:#1d4ed8,stroke:#93c5fd,stroke-width:2px,color:#ffffff
    classDef nodeOpt fill:#334155,stroke:#cbd5e1,stroke-width:1.5px,stroke-dasharray:4 3,color:#f8fafc
    classDef nodeStore fill:#065f46,stroke:#6ee7b7,stroke-width:2px,color:#ecfdf5

    class Boundary boundary
    class Clients,Bridge,Inference,Storage group
    class CLI,MCPO,CORE_OPS,AI_OPS,OLLAMA nodeCore
    class WEB,AUTH,VLLM,COMFY nodeOpt
    class WORK,REPO,AUDIT nodeStore
```

<details>
<summary><strong>Runtime topology &amp; optional Compose profiles</strong></summary>

- **Default path**: `agent_cli.py` talks to host Ollama on `127.0.0.1:11434` and `mcpo` on `127.0.0.1:8000` (all published ports bind to `127.0.0.1` only).
- **Opt-in Compose profiles** in [`docker-compose.yml`](docker-compose.yml): `--profile ollama` (containerized Ollama), `--profile webui` (Open WebUI on `:3000`), `--profile auth` (Caddy TLS/basic-auth proxy on `:8443`), and `--profile vllm` (vLLM on `:8001` — see [`docker-compose.yml`](docker-compose.yml) for Blackwell/WSL2 kernel notes).
- **Optional standalone client**: [`scripts/comfyui-generate.py`](scripts/comfyui-generate.py) submits API-format workflows to a loopback ComfyUI instance (`127.0.0.1:8188`) and writes images under `workspace/generated-images/`.

</details>

---

## Engineering Overview

| Layer | Component | Responsibility |
| --- | --- | --- |
| **Agent CLI** | [`agent_cli.py`](agent_cli.py) & [`agent/`](agent) | Stdlib-only Ask, Plan, and Agent modes; tool loop, planning, model routing, verified memory, semantic cache, history summarization, redacted JSONL audit |
| **Bridge** | [`mcpo/config.json`](mcpo/config.json) | Exposes 8 stdio MCP servers (`filesystem`, `fetch`, `local_ops`, `projects_ops`, `rag_ops`, `vision_ops`, `audio_ops`, `nlp_ops`) as OpenAPI endpoints |
| **Ops & Files** | [`mcp/local_ops.py`](mcp/local_ops.py) · [`mcp/projects_ops.py`](mcp/projects_ops.py) | Git/GPU/report/eval state introspection; opt-in read-only access to `/projects`, `/configs`, `/logs` |
| **Retrieval** | [`mcp/rag_ops.py`](mcp/rag_ops.py) | Local Ollama embeddings (`nomic-embed-text`) + SQLite vector/hybrid search index under `workspace/.rag/` |
| **Multimodal & NLP** | [`mcp/vision_ops.py`](mcp/vision_ops.py) · [`mcp/audio_ops.py`](mcp/audio_ops.py) · [`mcp/nlp_ops.py`](mcp/nlp_ops.py) | Allowlisted image Q&A (`qwen2.5vl:7b`), local Whisper transcription & Piper WAV synthesis, redacted sentiment/text classification |
| **Automation & Evals** | [`scripts/`](scripts) & [`eval/`](eval) | Smoke tests, nightly triage, audit viewer, HPC throughput/VRAM benchmark, and tool-use/RAG/vision/NLP/memory/story eval suites |

---

## Security & Reliability Design

| Boundary | Enforcement |
| --- | --- |
| **Repo writes** | Ask and Plan are read-only; Agent mode writes only under `--repo` with `--apply` and interactive diff confirmation, verified in an isolated temp copy first |
| **Filesystem & mounts** | `workspace/` is the only writable MCP mount; `/repo`, `/projects`, `/configs`, `/logs`, and `/data/reports` mount `:ro` |
| **Path & size caps** | Symlinks are resolved before allowlist checks; sensitive files (`.env`, `.pem`, `.key`, `.p12`, `.pfx`, `id_rsa`, `id_ed25519`) are blocked. Caps: 32 KB text read, 1 MB write, 10 MiB vision image, 25 MiB audio read / 50 MiB `.wav` output, 8,000-char NLP input |
| **Redaction & network** | Common credential formats are redacted before `.agent/audit/` JSONL logging and `nlp_ops` inference; services bind `127.0.0.1` only (`comfyui-generate.py` enforces loopback HTTP) |
| **Execution & VRAM** | Agent runs cap at `10` tool steps (`MAX_TOOL_STEPS`); sized for a 16 GB GPU (`qwen3:8b` ~7 GB, `qwen3:14b` ~11 GB at 16k context) |

---

## Benchmarks & Evals

Run the combined agent + RAG summary table against your local Ollama instance:

```bash
python3 scripts/run-eval-summary.py ollama/qwen3:8b
```

| Suite | Command | What it measures |
| --- | --- | --- |
| **Agent + RAG summary** | `python3 scripts/run-eval-summary.py ollama/qwen3:8b` | 7-case tool-use suite (`eval/cases/`) + RAG hybrid hit@1 (`eval/rag/`) and wall time |
| **Eval history trend** | `python3 scripts/eval-summary.py` | Historical pass rates and p95 case latency from `eval/history.jsonl` |
| **Vision** | `python3 scripts/eval-vision.py` | OCR, chart, and object counting on synthetic fixtures (`eval/vision/`) |
| **NLP sentiment** | `python3 scripts/eval-nlp.py --mode prompt` | 24-case sentiment macro-F1 & per-class metrics (`eval/nlp/sentiment-cases.json`) |
| **Run memory** | `python3 scripts/eval-memory.py` | Verified-run memory recall & distractor exclusion (`eval/memory/`) |
| **Story generation** | `python3 scripts/generate-story.py --eval` | Non-empty & bounded-length checks on `eval/generative/story-prompts.json` |
| **HPC benchmark** | `python3 scripts/benchmark-ollama.py` | Tokens/sec and sampled NVIDIA VRAM across `qwen3` 4b / 8b / 14b |
| **Unit tests & lint** | `python3 -m pytest -q tests && ruff check .` | Offline unit suite and Python lint rules |

---

## Getting Started

1. **Install dev dependencies & start the stack** (see [QUICKSTART.md](QUICKSTART.md) for WSL2 details):

   ```bash
   python3 -m pip install -r requirements.txt
   wsl bash -lc 'docker compose up -d --build'
   ollama pull qwen3:8b
   ```

2. **Verify health, GPU residency, and CLI**:

   ```bash
   wsl bash -lc 'bash scripts/smoke-test.sh'
   python3 agent_cli.py ask "What does this repository do?"
   python3 agent_cli.py agent --plan-first "Fix the failing test"   # dry-run
   ```

Inside WSL2, `Makefile` targets (`make up`, `make smoke`, `make eval`, `make gpu`, `make agent-ask`, etc.) wrap the same commands.

---

## Documentation

| Guide | Topic |
| --- | --- |
| [QUICKSTART.md](QUICKSTART.md) | Prerequisites, stack startup, smoke test, CLI modes, nightly cron, troubleshooting |
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | Environment variables, `mcpo` settings, and 16 GB GPU VRAM table |
| [PROJECTS.md](PROJECTS.md) | Opt-in read-only `/projects`, `/configs`, `/logs` mounts and access matrix |
| [docs/RAG.md](docs/RAG.md) | Indexing, hybrid search (`HYBRID_WEIGHT`), query rewriting, sweeps |
| [docs/VISION.md](docs/VISION.md) · [docs/AUDIO.md](docs/AUDIO.md) · [docs/NLP.md](docs/NLP.md) | Multimodal and NLP MCP tools, allowlists, and evaluations |
| [docs/COMFYUI.md](docs/COMFYUI.md) · [docs/STORY-GENERATION.md](docs/STORY-GENERATION.md) · [docs/HPC-BENCHMARK.md](docs/HPC-BENCHMARK.md) | Local ComfyUI workflow runner, bounded story mode, and Ollama throughput/VRAM benchmark |
| [docs/FRAMEWORK-ANALYSIS.md](docs/FRAMEWORK-ANALYSIS.md) · [workspace/README.md](workspace/README.md) | Stdlib core vs. LangChain/LangGraph/HF trade-offs; writable sandbox layout |

## License

View [LICENSE](LICENSE).
