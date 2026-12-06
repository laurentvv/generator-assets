#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ComfyUI headless driver for the PBR Material Generator custom node.

Drives aimpowerment/ComfyUI-PBR-Material-Generator (Apache-2.0, USER VALIDATED
2026-12-06, MEMORY_BANK §1.74) through the real ComfyUI HTTP API: one headless
server session per batch (--cpu: the node is pure tensor math, no model, no
GPU needed — zero VRAM contention), image upload via /upload/image, an
API-format graph LoadImage -> FullPBRThreeJSPreview -> 6x SaveImage, then
/view downloads. The Three.js 3D preview of the node is browser-only and NOT
part of this path.

Server-only like core/usvg.py: one ComfyUI session, batch after batch. The
caller gets the server stopped in all cases (try/finally in generate_pbr_maps).
"""

import json
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Node exposed by the custom node (pbr_material_node.py, NODE_CLASS_MAPPINGS).
PBR_NODE_NAME = "FullPBRThreeJSPreview"

# The six returned maps, in RETURN_TYPES order (base_color .. ao_map).
PBR_MAPS = ("base_color", "depth_map", "normal_map", "roughness_map", "metalness_map", "ao_map")

# Default node parameters - mirror of FullPBRThreeJSPreview.INPUT_TYPES
# (required block, 2026-12-06). Values survive a node update thanks to the
# explicit graph we send; upstream defaults changing silently is exactly what
# pinning them here avoids.
DEFAULT_NODE_PARAMS: Dict[str, Any] = {
    "delight_strength": 0.0,
    "depth_contrast": 1.0,
    "depth_smoothness": 1,
    "invert_depth": False,
    "normal_strength": 2.0,
    "normal_blur": 0,
    "detail_mix": 0.35,
    "invert_normal_y": False,
    "roughness_base": 0.5,
    "roughness_contrast": 1.2,
    "invert_roughness": True,
    "metalness_threshold": 0.65,
    "metalness_strength": 0.0,
    "ao_strength": 1.2,
    "ao_radius": 8,
}

_HEALTH_TIMEOUT_S = 180.0  # torch import + init measured ~21 s cold; keep margin
_QUEUE_TIMEOUT_S = 300.0  # per image (CPU mode: a 1024^2 image runs in seconds)


def free_port() -> int:
    """Returns a free localhost port for the headless server."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_comfyui(
    comfyui_dir: str,
    python_exe: str,
    use_gpu: bool = False,
) -> Tuple[subprocess.Popen, int, str]:
    """Starts ComfyUI headless and waits for /system_stats.

    Returns (process, port, log_path). The caller MUST stop the process (see
    stop_comfyui). Raises RuntimeError with the log path if the server dies
    or never becomes ready. CPU mode by default: the PBR node runs pure
    tensor math, so the GPU is neither needed nor contended.
    """
    if not Path(comfyui_dir).is_dir():
        raise FileNotFoundError(f"ComfyUI directory not found: {comfyui_dir}")
    if not Path(python_exe).exists():
        raise FileNotFoundError(f"ComfyUI python interpreter not found: {python_exe}")

    port = free_port()
    log_handle = tempfile.NamedTemporaryFile(
        prefix="comfyui_pbr_", suffix=".log", delete=False, mode="w"
    )
    log_path = log_handle.name
    command = [
        python_exe,
        "main.py",
        "--port", str(port),
        "--disable-auto-launch",
    ]
    if not use_gpu:
        command.append("--cpu")
    process = subprocess.Popen(
        command,
        cwd=comfyui_dir,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
    )
    log_handle.close()

    start = time.monotonic()
    while time.monotonic() - start < _HEALTH_TIMEOUT_S:
        if process.poll() is not None:
            raise RuntimeError(
                f"ComfyUI exited early (code {process.returncode}). Log: {log_path}"
            )
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/system_stats", timeout=2
            ) as response:
                response.read()
                return process, port, log_path
        except (urllib.error.URLError, ConnectionError, OSError):
            pass
        time.sleep(0.5)
    stop_comfyui(process)
    raise RuntimeError(
        f"ComfyUI did not become ready within {_HEALTH_TIMEOUT_S:.0f}s. Log: {log_path}"
    )


def stop_comfyui(process: subprocess.Popen) -> None:
    """Stops the headless ComfyUI session."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=15)


def upload_image(port: int, image_path: str) -> Tuple[str, str]:
    """Uploads `image_path` to the server input dir via /upload/image.

    Returns (server filename, subfolder) as accepted by the LoadImage node.
    Stdlib multipart (no requests dependency in core/).
    """
    source = Path(image_path)
    if not source.exists():
        raise FileNotFoundError(f"Input image not found: {source}")
    boundary = "----comfy_pbr_" + uuid.uuid4().hex
    fields = [
        ("type", "input"),
        ("overwrite", "true"),
        ("subfolder", "pbr_workflow"),
    ]
    parts: List[bytes] = []
    for name, value in fields:
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
            f"\r\n\r\n{value}\r\n".encode("utf-8")
        )
    parts.append(
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="image"; '
            f'filename="{urllib.parse.quote(source.name)}"\r\nContent-Type: application/octet-stream'
            "\r\n\r\n"
        ).encode("utf-8")
    )
    parts.append(source.read_bytes())
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/upload/image",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        result = json.loads(response.read())
    return result["name"], result.get("subfolder", "")


def build_pbr_graph(
    uploaded_name: str,
    uploaded_subfolder: str,
    prefix: str,
    params: Dict[str, Any],
) -> Dict[str, Any]:
    """Builds the API-format graph LoadImage -> PBR node -> 6x SaveImage.

    `params` holds the node knobs; unknown keys raise (typos must fail loud,
    not silently run on defaults).
    """
    unknown = set(params) - set(DEFAULT_NODE_PARAMS)
    if unknown:
        raise ValueError(f"Unknown PBR node parameter(s): {sorted(unknown)}")
    node_inputs = dict(DEFAULT_NODE_PARAMS)
    node_inputs.update(params)

    image_ref = (
        f"{uploaded_subfolder}/{uploaded_name}" if uploaded_subfolder else uploaded_name
    )
    graph: Dict[str, Any] = {
        "1": {
            "class_type": "LoadImage",
            "inputs": {"image": image_ref},
        },
        "2": {"class_type": PBR_NODE_NAME, "inputs": {"image": ["1", 0], **node_inputs}},
    }
    for index, map_name in enumerate(PBR_MAPS):
        graph[str(3 + index)] = {
            "class_type": "SaveImage",
            "inputs": {
                "images": ["2", index],
                "filename_prefix": f"{prefix}_{map_name}",
            },
        }
    return graph


def _queue_and_wait(port: int, graph: Dict[str, Any]) -> Dict[str, Any]:
    """Queues the graph via /prompt and polls /history until completion.

    Returns the history entry (outputs). Raises RuntimeError on execution
    error or timeout, with the node error message when available.
    """
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/prompt",
        data=json.dumps({"prompt": graph, "client_id": "comfy_pbr"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            prompt_id = json.loads(response.read())["prompt_id"]
    except urllib.error.HTTPError as error:
        # A bare HTTPError 400 loses ComfyUI's JSON error body (e.g. node
        # renamed by a custom-node update) - surface it for diagnosability.
        detail = error.read().decode("utf-8", errors="replace")[:1000]
        raise RuntimeError(
            f"ComfyUI rejected the prompt (HTTP {error.code}): {detail}"
        ) from error

    start = time.monotonic()
    while time.monotonic() - start < _QUEUE_TIMEOUT_S:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/history/{prompt_id}", timeout=30
        ) as response:
            history = json.loads(response.read())
        if prompt_id in history:
            entry = history[prompt_id]
            status = entry.get("status", {})
            if status.get("status_str") == "error" or not status.get("completed"):
                messages = [
                    m[1] for m in status.get("messages", []) if m[0] == "execution_error"
                ]
                raise RuntimeError(
                    "ComfyUI execution error: "
                    + (json.dumps(messages[0])[:1500] if messages else str(status))
                )
            return entry
        time.sleep(0.5)
    raise RuntimeError(
        f"PBR execution timed out after {_QUEUE_TIMEOUT_S:.0f}s (prompt {prompt_id})"
    )


def _download_view(port: int, image_info: Dict[str, Any], dest: Path) -> None:
    """Downloads one /view result image to `dest`."""
    query = urllib.parse.urlencode(
        {
            "filename": image_info["filename"],
            "type": image_info.get("type", "output"),
            "subfolder": image_info.get("subfolder", ""),
        }
    )
    with urllib.request.urlopen(
        f"http://127.0.0.1:{port}/view?{query}", timeout=60
    ) as response:
        dest.write_bytes(response.read())


def generate_pbr_maps(
    image_paths: List[str],
    output_dir: str,
    node_params: Optional[Dict[str, Any]] = None,
    comfyui_dir: str = "",
    python_exe: str = "",
    use_gpu: bool = False,
) -> Dict[str, Any]:
    """Runs the full PBR pipeline for one or more images on one server session.

    Each input image produces six files `{stem}_pbr_{map}.png` in `output_dir`
    (PBR_MAPS order). Raises (after stopping the server) when any image fails;
    files of already-successful images stay on disk.
    """
    from core.config import DEFAULT_COMFYUI_DIR, DEFAULT_COMFYUI_PYTHON

    if not image_paths:
        raise ValueError("generate_pbr_maps requires at least one image")
    params = dict(DEFAULT_NODE_PARAMS if node_params is None else node_params)
    dest_dir = Path(output_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    process, port, log_path = start_comfyui(
        comfyui_dir or DEFAULT_COMFYUI_DIR,
        python_exe or DEFAULT_COMFYUI_PYTHON,
        use_gpu=use_gpu,
    )
    items: List[Dict[str, Any]] = []
    try:
        for image_path in image_paths:
            source = Path(image_path)
            started = time.monotonic()
            name, subfolder = upload_image(port, image_path)
            graph = build_pbr_graph(name, subfolder, f"pbr_{source.stem}", params)
            entry = _queue_and_wait(port, graph)
            files: List[str] = []
            outputs = entry.get("outputs", {})
            # Collect SaveImage outputs in PBR_MAPS order (node ids 3..8).
            for index, map_name in enumerate(PBR_MAPS):
                infos = outputs.get(str(3 + index), {}).get("images", [])
                if not infos:
                    raise RuntimeError(
                        f"No output image for map '{map_name}' (input: {source.name})"
                    )
                dest = dest_dir / f"{source.stem}_pbr_{map_name}.png"
                _download_view(port, infos[0], dest)
                files.append(str(dest))
            elapsed = time.monotonic() - started
            items.append(
                {
                    "input": str(source),
                    "files": files,
                    "elapsed_s": round(elapsed, 2),
                }
            )
    finally:
        stop_comfyui(process)
    return {"items": items, "server_log": log_path}
