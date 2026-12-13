"""Run a local ComfyUI API workflow and save generated images under workspace/."""

import argparse
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT / "workspace"
OUTPUT_DIR = WORKSPACE / "generated-images"
DEFAULT_URL = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188")
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_IMAGES = 16
POLL_INTERVAL_SECONDS = 2
DEFAULT_TIMEOUT_SECONDS = 600
ALLOWED_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}


def validated_base_url(value: str) -> str:
    """Require ComfyUI to be reached through loopback only."""
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("ComfyUI URL must be an http loopback URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("ComfyUI URL must not contain credentials, query, or fragment")
    return value.rstrip("/")


def replace_prompt(value: Any, prompt: str) -> Any:
    """Replace the literal prompt placeholder in a workflow JSON structure."""
    if isinstance(value, str):
        return value.replace("__PROMPT__", prompt)
    if isinstance(value, list):
        return [replace_prompt(item, prompt) for item in value]
    if isinstance(value, dict):
        return {key: replace_prompt(item, prompt) for key, item in value.items()}
    return value


def post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body,
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"ComfyUI request failed: {exc}") from exc
    if not isinstance(result, dict):
        raise RuntimeError("ComfyUI returned an unexpected JSON response")
    return result


def wait_for_history(base_url: str, prompt_id: str, timeout: int) -> dict[str, Any]:
    """Poll ComfyUI history until the submitted prompt has completed."""
    deadline = time.monotonic() + timeout
    encoded_id = urllib.parse.quote(prompt_id, safe="")
    while time.monotonic() < deadline:
        request = urllib.request.Request(f"{base_url}/history/{encoded_id}")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                history = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Could not read ComfyUI job status: {exc}") from exc
        entry = history.get(prompt_id) if isinstance(history, dict) else None
        if isinstance(entry, dict):
            status = entry.get("status", {})
            if isinstance(status, dict) and status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI workflow failed: {status.get('messages', status)}")
            if entry.get("outputs"):
                return entry
        time.sleep(POLL_INTERVAL_SECONDS)
    raise TimeoutError(f"ComfyUI job {prompt_id} did not finish within {timeout} seconds")


def save_image(base_url: str, image_info: dict[str, Any], output_dir: Path, index: int) -> Path:
    """Validate and save one output image using a client-generated filename."""
    filename = image_info.get("filename")
    if not isinstance(filename, str) or Path(filename).name != filename:
        raise RuntimeError("ComfyUI returned an unsafe image filename")
    subfolder = image_info.get("subfolder", "")
    if (not isinstance(subfolder, str) or Path(subfolder).is_absolute()
            or ".." in Path(subfolder).parts):
        raise RuntimeError("ComfyUI returned an unsafe image subfolder")
    if image_info.get("type", "output") != "output":
        raise RuntimeError("ComfyUI image type must be output")
    params = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder,
                                    "type": "output"})
    request = urllib.request.Request(f"{base_url}/view?{params}")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content_type = response.headers.get_content_type()
            image_data = response.read(MAX_IMAGE_BYTES + 1)
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not download ComfyUI image: {exc}") from exc
    if content_type not in ALLOWED_MIME_TYPES:
        raise RuntimeError(f"ComfyUI returned unsupported image type: {content_type}")
    if len(image_data) > MAX_IMAGE_BYTES:
        raise RuntimeError("ComfyUI image exceeded 20 MiB limit")
    if not image_data:
        raise RuntimeError("ComfyUI returned an empty image")
    extension = mimetypes.guess_extension(content_type) or ".img"
    destination = output_dir / f"{uuid.uuid4().hex}-{index}{extension}"
    with destination.open("xb") as handle:
        handle.write(image_data)
    return destination


def collect_images(base_url: str, history: dict[str, Any], output_dir: Path) -> list[Path]:
    """Download image outputs using safe generated names into the workspace."""
    output_dir.mkdir(parents=True, exist_ok=True)
    workspace_real = WORKSPACE.resolve()
    output_real = output_dir.resolve()
    if not output_real.is_relative_to(workspace_real):
        raise ValueError("image output directory resolves outside workspace")

    saved = []
    image_index = 0
    outputs = history.get("outputs", {})
    for node_output in outputs.values():
        if not isinstance(node_output, dict):
            continue
        for image_info in node_output.get("images", []):
            if not isinstance(image_info, dict):
                continue
            if image_index >= MAX_IMAGES:
                raise RuntimeError(f"ComfyUI returned more than {MAX_IMAGES} images")
            image_index += 1
            saved.append(save_image(base_url, image_info, output_real, image_index))
    if not saved:
        raise RuntimeError("ComfyUI workflow completed without image outputs")
    return saved


def generate(workflow_path: Path, prompt: str, base_url: str, timeout: int) -> list[Path]:
    """Submit a workflow, wait for completion, and collect images in workspace."""
    workflow = json.loads(workflow_path.read_text(encoding="utf-8"))
    if not isinstance(workflow, dict) or not workflow:
        raise ValueError("workflow must be a non-empty ComfyUI API workflow object")
    workflow = replace_prompt(workflow, prompt)
    client_id = str(uuid.uuid4())
    queued = post_json(f"{base_url}/prompt", {"prompt": workflow, "client_id": client_id})
    prompt_id = queued.get("prompt_id")
    if not isinstance(prompt_id, str) or not prompt_id:
        raise RuntimeError(f"ComfyUI did not return a prompt_id: {queued}")
    history = wait_for_history(base_url, prompt_id, timeout)
    return collect_images(base_url, history, OUTPUT_DIR)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt", help="image-generation prompt")
    parser.add_argument("--workflow", type=Path, required=True,
                        help="ComfyUI API-format workflow JSON containing __PROMPT__")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    args = parser.parse_args()
    if args.timeout < 1:
        parser.error("--timeout must be positive")
    try:
        base_url = validated_base_url(args.url)
        paths = generate(args.workflow, args.prompt, base_url, args.timeout)
    except (OSError, ValueError, RuntimeError, TimeoutError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for path in paths:
        print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
