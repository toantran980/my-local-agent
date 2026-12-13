# Local ComfyUI image generation

The optional client submits an API-format workflow to an already-running local
ComfyUI server. It does not install ComfyUI, download checkpoints, or change the
Docker stack. Export a workflow in ComfyUI's API format, then replace the positive
prompt text value with the literal `__PROMPT__` and save the JSON file.

```bash
python3 scripts/comfyui-generate.py \
  --workflow path/to/workflow-api.json \
  "A small glass greenhouse on a rooftop at sunset"
```

The default endpoint is `http://127.0.0.1:8188`; override it with `--url` or
`COMFYUI_URL`. For safety, the client accepts only HTTP loopback endpoints. Images
are saved with unique names under `workspace/generated-images/`, which is inside
the agent's writable workspace. The client rejects output paths outside that
workspace, non-output folders, unsupported MIME types, files over 20 MiB, and jobs
returning more than 16 images. It waits up to 600 seconds by default; use
`--timeout` to change the limit.

ComfyUI and its workflow remain responsible for model loading and image generation.
The workflow must be in ComfyUI API format and must produce at least one Save Image
output. The generated files are local and are not uploaded by this client.
