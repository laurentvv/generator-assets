#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lifecycle of the headless localhost servers driven by the factory.

Shared by the llama-server clients (core/usvg.py, core/ocr_minicpm.py) and the
ComfyUI driver (core/comfy_pbr.py): pick a free port, spawn with the output in
a log file, wait until ready, and never leave a server (and its VRAM) behind —
including when the wait is interrupted by Ctrl+C.
"""

import json
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

POLL_S = 0.5


def free_port() -> int:
    """Returns a free localhost port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_server(
    command: List[str],
    ready_url: str,
    *,
    name: str,
    log_prefix: str,
    timeout: float,
    is_ready: Callable[[bytes], bool] = lambda body: True,
    cwd: Optional[str] = None,
) -> Tuple[subprocess.Popen, str]:
    """Starts `command` and polls `ready_url` until `is_ready(body)`.

    Returns (process, log_path); the caller MUST call stop_server(). Raises
    RuntimeError with the log path if the server dies or never becomes ready.
    """
    with tempfile.NamedTemporaryFile(prefix=log_prefix, suffix=".log", delete=False, mode="w") as log:
        log_path = log.name
        process = subprocess.Popen(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT)
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"{name} exited early (code {process.returncode}). Log: {log_path}")
            try:
                with urllib.request.urlopen(ready_url, timeout=2) as response:
                    if is_ready(response.read()):
                        return process, log_path
            except (urllib.error.URLError, OSError):
                pass  # not listening yet, or still loading (HTTP 503)
            time.sleep(POLL_S)
        raise RuntimeError(f"{name} did not become ready within {timeout:.0f}s. Log: {log_path}")
    except BaseException:
        stop_server(process)
        raise


def stop_server(process: subprocess.Popen, timeout: float = 15.0) -> None:
    """Stops a server (terminate, then kill) and releases its VRAM."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=timeout)


def start_llama_server(
    llama_server: str,
    model: str,
    mmproj: str,
    *,
    ngl: int,
    log_prefix: str,
    timeout: float,
    ctx_size: Optional[int] = None,
) -> Tuple[subprocess.Popen, int, str]:
    """Starts llama-server on a vision model. Returns (process, port, log_path)."""
    for path, role in ((llama_server, "llama-server"), (model, "model"), (mmproj, "mmproj")):
        if not Path(path).exists():
            raise FileNotFoundError(f"{role} not found: {path}")
    port = free_port()
    command = [
        llama_server, "-m", model, "--mmproj", mmproj,
        "--host", "127.0.0.1", "--port", str(port), "-ngl", str(ngl),
    ]
    if ctx_size:
        command += ["--ctx-size", str(ctx_size)]
    process, log_path = start_server(
        command, f"http://127.0.0.1:{port}/health",
        name="llama-server", log_prefix=log_prefix, timeout=timeout,
        is_ready=lambda body: json.loads(body).get("status") == "ok",
    )
    return process, port, log_path


IMAGE_MIME_TYPES: Dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}


def image_mime(path: str) -> str:
    """MIME type of an image from its extension (PNG when unknown)."""
    return IMAGE_MIME_TYPES.get(Path(path).suffix.lower(), "image/png")
