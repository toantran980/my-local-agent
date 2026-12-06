# my-local-agent

A local-first AI agent stack that pairs a stdlib-only terminal coding agent with Ollama, MCP tools, and a retrieval system running on a Windows/WSL2 workstation. It combines GPU-aware inference, guarded file changes, auditable tool runs, and repeatable evals in a self-hosted setup.

## Architecture

```mermaid
flowchart LR
    subgraph Host[Windows host · localhost boundary]
        subgraph WSL[WSL2 + Docker Desktop]
            CLI[agent_cli.py<br/>Ask · Plan · Agent]
            MCPO[mcpo<br/>MCP to OpenAPI bridge]
            WEB[Open WebUI<br/>optional]
            OLLAMA[Ollama<br/>default inference]
            VLLM[vLLM<br/>optional high-throughput inference]
            WORK[(workspace<br/>writable sandbox)]
            REPO[(repo / projects / configs / logs<br/>read-only mounts)]
            AUDIT[(.agent/audit<br/>redacted JSONL)]
        end
    end
    CLI -->|HTTP inference| OLLAMA
    CLI -->|RAG and tool calls| MCPO
    WEB -->|OpenAPI tools| MCPO
    MCPO -->|stdio MCP servers| TOOLS[local_ops · projects_ops<br/>rag_ops · vision_ops]
    TOOLS --> WORK
    TOOLS --> REPO
    CLI --> AUDIT
    CLI -. optional OpenAI-compatible endpoint .-> VLLM
    WEB -. optional chat .-> OLLAMA
    classDef boundary fill:#eef6ff,stroke:#3b82f6,color:#111827
    class Host,WSL boundary
```

All published service ports bind to `127.0.0.1`. Ollama runs on the Windows host by default, or in the optional `ollama` Compose profile. The optional `vllm` profile serves an OpenAI-compatible endpoint at `http://localhost:8001/v1`; its Blackwell/WSL2 kernel constraints are documented in the Compose configuration and project notes. Open WebUI and vLLM are opt-in profiles.

## Engineering overview

| Component                                              | Role                                                                                                        |
| ------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------- |
| [`agent_cli.py`](agent_cli.py) and [`agent/`](agent) | Dependency-free Ask, Plan, and Agent modes; tool loop, planning, routing, memory, cache, audit, and history |
| [`mcp/local_ops.py`](mcp/local_ops.py)                | Git, GPU, system, and report tools                                                                          |
| [`mcp/projects_ops.py`](mcp/projects_ops.py)          | Optional read-only project, config, and log access                                                          |
| [`mcp/rag_ops.py`](mcp/rag_ops.py)                    | Local embeddings, SQLite indexing, semantic and hybrid retrieval                                            |
| [`mcp/vision_ops.py`](mcp/vision_ops.py)              | Allowlisted local image questions through Ollama vision models                                              |
| [`mcp/audio_ops.py`](mcp/audio_ops.py)                | Workspace-confined local audio transcription and Piper text-to-speech                                       |
| [`mcpo/config.json`](mcpo/config.json)                | MCP server configuration exposed to HTTP clients through mcpo                                               |
| [`scripts/`](scripts) and [`eval/`](eval)            | Smoke checks, tool-use, RAG and vision evals, nightly triage                                                |

## Security & Reliability Design

- Agent writes are confined to the selected `--repo` and require `--apply`. Proposed changes are staged for a human to review and confirm before they are written; Ask and Plan remain read-only.
- The MCP workspace is the only writable mount. Repository, project, config, log, and report views are mounted read-only where applicable; RAG reads source files and writes its SQLite index under `workspace/.rag/`.
- Text reads are capped at 32 KB and writes at 1 MB. Vision reads are allowlisted (default `/workspace`) and capped at 10 MiB; symlinks are resolved before access checks.
- Sensitive paths, including credential files, are blocked from tool access. Credentials are redacted before JSONL audit events are written under `.agent/audit/`.
- Services bind to localhost because Ollama's API has no authentication. Vision image contents go to the configured Ollama endpoint; use a trusted local endpoint for private images.
- The agent loop is capped at 10 tool steps. The default local inference target is sized for a 16 GB GPU: `qwen3:8b` is about 7 GB and `qwen3:14b` about 11 GB at 16k context, leaving headroom for runtime use.

## Benchmarks & Evals

The repository has seven agent tool-use prompt cases in `eval/cases/`, RAG retrieval fixtures in `eval/rag/`, and three vision fixtures in `eval/vision/`. Results depend on the installed model and local GPU. Generate a current README-ready table by running:

```bash
python3 scripts/run-eval-summary.py ollama/qwen3:8b
```

The command runs the agent suite and RAG hybrid retrieval eval, then prints pass rates and average wall time per case. Latency includes suite startup and setup, so it is a comparison signal for repeat runs on the same machine, not token-generation latency. Existing historical tool-eval runs are shown with `python3 scripts/eval-summary.py`; they predate the current seven-case suite and should not be presented as current results.

| Evaluation             |                              Result | Pass rate | Average wall time / case |
| ---------------------- | ----------------------------------: | --------: | -----------------------: |
| Agent tool-use prompts | Run `scripts/run-eval-summary.py` |        — |                       — |
| RAG hybrid hit@1       | Run `scripts/run-eval-summary.py` |        — |                       — |

Additional checks: `python3 scripts/eval-vision.py` measures local image-question fixture facts, and `python3 -m pytest -q tests` runs the unit suite. The retrieval eval compares vector-only and hybrid hit@1; optional query rewriting and reranking can also be enabled. See [docs/RAG.md](docs/RAG.md) and [docs/VISION.md](docs/VISION.md).

## Key Trade-offs

- `agent_cli.py` and `agent/` use only the Python standard library (`urllib` for HTTP). This keeps the core easy to install and inspect in a constrained local environment, at the cost of implementing small HTTP and orchestration helpers directly.
- Ollama is the dependable default for local model serving; vLLM is an optional higher-throughput path with additional GPU/runtime setup.
- Retrieval uses a local SQLite index and local embeddings to avoid a hosted vector database; indexing and model calls add local setup and latency.
- Tool and RAG behavior is deliberately bounded and auditable, which favors reviewability and safe local iteration over unrestricted automation.

## Getting started

[QUICKSTART.md](QUICKSTART.md) covers prerequisites, setup, smoke tests, evals, nightly triage, and troubleshooting. The short path is:

```bash
python3 -m pip install -r requirements.txt
wsl bash -lc 'docker compose up -d --build'
ollama pull qwen3:8b
wsl bash -lc 'bash scripts/smoke-test.sh'
python3 agent_cli.py ask "What does this repository do?"
```

`make up` and the other Make targets are available inside WSL2. See [docs/CONFIGURATION.md](docs/CONFIGURATION.md) for environment settings and GPU guidance, [PROJECTS.md](PROJECTS.md) for optional read-only external project access, and [workspace/README.md](workspace/README.md) for the agent sandbox.

## License

View [LICENSE](LICENSE).
