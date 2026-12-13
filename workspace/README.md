This is the agent's file sandbox.

The `filesystem` MCP tool (through mcpo) can read and write only this
directory. It is shared between:

  WSL2/host : ./workspace
  mcpo      : /workspace

Other local services also read from or store runtime state inside this sandbox:

- `rag_ops` writes its SQLite retrieval index under `workspace/.rag/`.
- `vision_ops` reads allowed images here ([the vision guide](../docs/VISION.md)).
- `audio_ops` reads audio and writes new `.wav` files here ([the audio guide](../docs/AUDIO.md)).
- `nlp_ops` reads allowed text files here ([the NLP guide](../docs/NLP.md)).
- `agent_cli.py` stores verified run memory in `workspace/memory/` and the
  optional semantic cache in `workspace/.agent/`.
- `scripts/comfyui-generate.py` writes generated images under
  `workspace/generated-images/` ([the ComfyUI guide](../docs/COMFYUI.md)).

Use it for the smoke test: ask the model to write a file here, then check it
shows up on the host.