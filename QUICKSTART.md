# Quickstart

The 60-second version of [README.md](README.md). Commands are copy-pasteable and
match what is actually in this repo.

**Prerequisites:** Windows 10/11, Docker Desktop running on the **WSL2** backend,
an NVIDIA GPU with a current driver, and `wsl` on your PATH. Everything else comes
from the compose file.

For the complete local Python development environment, install
`requirements.txt` (runtime, bridge, tests, and lint tools). The mcpo Docker
image installs only its runtime dependencies from `mcpo/requirements.txt` when
Compose builds it.

```bash
python3 -m pip install -r requirements.txt
```

**Portable paths.** Set `MY_LOCAL_AGENT_ROOT` to your repo root as a WSL path.
Every command below falls back to the current directory, so you can skip this if
you `cd` into the repo first.

```bash
export MY_LOCAL_AGENT_ROOT="/mnt/c/Users/yourname/my-local-agent"
```

---

## 1. Start the stack

```bash
wsl bash -lc 'cd "${MY_LOCAL_AGENT_ROOT:-$(pwd)}" && docker compose up -d --build'
```

| Service    | Port  | Purpose                                                                                                                |
| ---------- | ----- | ---------------------------------------------------------------------------------------------------------------------- |
| ollama     | 11434 | Inference. Default: the Ollama on your host. Docker container is opt-in: `--profile ollama` (quit host Ollama first) |
| open-webui | 3000  | Chat UI, opt-in: `docker compose --profile webui up -d open-webui`                                                   |
| mcpo       | 8000  | MCP → OpenAPI bridge (8 servers)                                                                                      |

The first build downloads the container images. Pull the default model into the
active Ollama instance before the smoke test:

```bash
ollama pull qwen3:8b
```

Later starts reuse the downloaded images and model. `make up` works only where
`make` is installed (inside WSL2, not native Windows PowerShell). Port 11434
must be reachable by the configured Ollama instance. The default setup uses
Ollama on the host. If using the optional Ollama container, stop host Ollama
first because both use port 11434, then pull the model with
`docker exec local_ollama ollama pull qwen3:8b`.

## 2. Verify

```bash
wsl bash -lc 'cd "${MY_LOCAL_AGENT_ROOT:-$(pwd)}" && bash scripts/smoke-test.sh'
```

Expect `SMOKE: PASS` plus a GPU row for `qwen3:8b` — that row is the proof the
model is on the GPU rather than the CPU. The script checks, in order: Ollama is
alive, a chat completion round-trips, mcpo exposes its tools, the model is
VRAM-resident, and `agent_cli.py ask` works.

## 3. Talk to it

```bash
# Chat UI (only if you enabled the webui profile)
start http://localhost:3000

# Or the OpenAI-compatible API from a Windows terminal
curl -s http://localhost:11434/v1/chat/completions -H "Content-Type: application/json" -d '{"model":"qwen3:8b","messages":[{"role":"user","content":"Hello"}]}'
```

From a WSL2 terminal, drive the agent directly:

```bash
python3 agent_cli.py ask "What is 2+2?"
python3 agent_cli.py plan "Add health checks"
python3 agent_cli.py agent "Fix the syntax error"          # dry-run
python3 agent_cli.py agent --apply "Fix the syntax error"  # writes under --repo
python3 agent_cli.py ask --stream "Summarize this repo"    # live tokens
python3 agent_cli.py agent --plan-first "Fix the syntax error"  # plan, execute, replan
python3 agent_cli.py agent --plan-first --split-models "Implement a feature"
```

`--split-models` uses `AGENT_PLANNER_MODEL` and `AGENT_EXECUTOR_MODEL` when those
models are installed; otherwise it reports the fallback to `--model`. The optional
semantic answer cache is off by default; set `AGENT_SEMANTIC_CACHE=1` to enable it
for tool-free Ask answers.

## 4. Nightly triage

```bash
wsl bash -lc 'cd "${MY_LOCAL_AGENT_ROOT:-$(pwd)}" && bash scripts/install-cron.sh'
wsl crontab -l | grep my-local-agent-nightly-triage
```

Installs a 5:00 PM daily entry (`CRON_HOUR` / `CRON_MIN` override). Reports land
in `reports/YYYY-MM-DD.md`. To get a draft PR per report as well, set `DRAFT_PR=1`
and `GH_REPO=owner/repo` before installing.

For the scheduled run, WSL must be running with cron active, and Ollama with the
configured `NIGHTLY_MODEL` must be reachable from WSL. Ollama can run on the
Windows host or in the optional Docker container; Docker is needed only for the
container setup. Check `logs/nightly-triage.log` if a report is missing.

Prove it works without waiting for cron:

```bash
wsl bash -lc 'cd "${MY_LOCAL_AGENT_ROOT:-$(pwd)}" && python3 scripts/nightly-triage.py'
```

You should see the tool loop run (`git_status`, `grep`, `gpu_status`,
`models_list`) and a new report appear in `reports/`. The job also appends runtime
and GPU VRAM samples to the gitignored `reports/telemetry.jsonl`; anomaly alerts
are reported after at least five historical samples are available.

## 5. Evaluation

```bash
wsl bash -lc 'cd "${MY_LOCAL_AGENT_ROOT:-$(pwd)}" && bash scripts/run-eval.sh && python3 scripts/eval-summary.py'
```

Expect `7/7 passed` and a pass-rate trend from `eval/history.jsonl`. That number
is the project's reliability answer.

Retrieval check for the `rag_ops` server (pull the embedding model first):

```bash
ollama pull nomic-embed-text      # host Ollama (default setup)
python3 scripts/eval-rag.py
```

Check verified-run memory recall against fixed cases:

```bash
python3 scripts/eval-memory.py
```

Calibrate the local tool-use LLM-as-judge against the fixed human-reviewed set:

```bash
python3 scripts/eval-tool-use.py --calibration eval/judge-calibration.json
```

The report includes mean absolute error, exact agreement, and within-one agreement.
It is a diagnostic measurement, not a correctness proof.

See [docs/RAG.md](docs/RAG.md) for retrieval settings and indexing details, and
[docs/HPC-BENCHMARK.md](docs/HPC-BENCHMARK.md) for `scripts/benchmark-ollama.py`.
---

## 6. Vision image questions (optional)

The `vision_ops` MCP server can answer questions about images in the mounted
workspace. The default model is installed with `ollama pull qwen2.5vl:7b`.
Follow [docs/VISION.md](docs/VISION.md) to connect the tool and configure its
image access limits.

## 7. Audio transcription (optional)

The `audio_ops` MCP server transcribes audio files in `workspace/` and
synthesizes speech with a locally installed Piper voice. Rebuild mcpo:

```bash
wsl bash -lc 'cd "${MY_LOCAL_AGENT_ROOT:-$(pwd)}" && docker compose build mcpo && docker compose up -d mcpo'
```

Download a Piper voice with
`docker compose exec mcpo python -m piper_tts.download_voices en_US-lessac-medium --data-dir /workspace/voices`.
Call `transcribe_audio` with a supported file path such as
`/workspace/meeting.wav`, or `speak_text` with text and a new workspace WAV
path. Audio stays within the configured workspace allowlist; Whisper may
download its model on first use. See [docs/AUDIO.md](docs/AUDIO.md) for voice
setup, supported formats, size limits, and configuration.

## 8. Sentiment & text classification (optional)

The `nlp_ops` MCP server exposes `classify_sentiment`, `classify_text`, and
`classify_file` through `mcpo` using local Ollama (`qwen3:8b` by default) with
credential redaction and `/workspace` file limits. See [docs/NLP.md](docs/NLP.md)
for tool usage, optional `transformers` configuration, and the sentiment
evaluation runner.

## Troubleshooting

| Symptom                                                      | Fix                                                                                                                                                                                                                                                                                        |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `docker: command not found`                                | Start Docker Desktop; it provides the CLI in WSL2                                                                                                                                                                                                                                          |
| `connection refused :11434` or `Ollama is not reachable` | Confirm `http://localhost:11434/api/tags` works inside WSL. If Ollama is Windows-hosted but bound only to `127.0.0.1`, WSL may not be able to reach it; use WSL mirrored networking or configure an `OLLAMA_URL` reachable from WSL without exposing Ollama to an untrusted network. |
| Eval reports empty replies                                   | Start Ollama and confirm the requested model is listed by `/api/tags` from WSL; the eval script now stops before recording results if the endpoint/model is unavailable.                                                                                                                 |
| No GPU row in smoke test                                     | Model still pulling; re-run step 1                                                                                                                                                                                                                                                         |
| WebUI won't load on :3000                                    | Cold start is slow; retry after ~1 min                                                                                                                                                                                                                                                     |
| Cron reports not appearing                                   | Confirm WSL is running, `service cron status` is active, and `curl -fsS http://localhost:11434/api/tags` works inside WSL. Check `logs/nightly-triage.log`; reinstall with `CRON_HOUR=17 CRON_MIN=0` if the entry is missing or points to an old repo path. |

For model and environment settings, see [docs/CONFIGURATION.md](docs/CONFIGURATION.md).
For read-only access to your other project directories, see [PROJECTS.md](PROJECTS.md).
For optional tools and benchmarks, see [docs/VISION.md](docs/VISION.md),
[docs/AUDIO.md](docs/AUDIO.md), [docs/NLP.md](docs/NLP.md),
[docs/COMFYUI.md](docs/COMFYUI.md), [docs/STORY-GENERATION.md](docs/STORY-GENERATION.md),
and [docs/HPC-BENCHMARK.md](docs/HPC-BENCHMARK.md).

Inference and agent data are local by default. The optional `fetch` MCP server
can make HTTP requests when explicitly used.
