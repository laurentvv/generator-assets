#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Raster->SVG vectorizer - baidu/Unlimited-SVG (DeepSeek-OCR base, 3.3B MoE /
0.5B active per token, MIT) via llama.cpp `llama-server`.

Redraws raster images (photos, illustrations, game assets) as structured,
editable SVG code. Runs on the RX 6950 XT through the Vulkan backend like
every other llama.cpp tool of the factory - measured 373 t/s generation
(Q8_0 + mmproj F16, ~4-5 GB VRAM), 0.7-33 s per image.

Measured envelope (smoke 2026-12-03, MEMORY_BANK §1.73 - USER VALIDATED):
faithful stylized vectorization on rich/contrasted images at >=1024 px long
side and low temperature (0.1-0.3); circles near-perfect (0.2 % geometry
error); NOT reliable for precise multi-sided polygon icons (a hexagon
collapsed at every tested setting - use the craft vectorcraft app for exact
geometry). The ROCm/RDNA4 mmproj segfault reported by the GGUF quant author
does NOT reproduce on RDNA2/Vulkan (vision encoder stays on GPU).

Server-only like core/ocr_minicpm.py: one llama-server session, batch after
load, always shut down before returning (VRAM released, even on error).
"""

import base64
import json
import re
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List
from xml.etree import ElementTree

from core.config import (
    DEFAULT_LLAMA_SERVER,
    DEFAULT_USVG_MODEL,
    DEFAULT_USVG_MMPROJ,
)
from core.lottie_raster import resolve_resvg
from core.process import run_engine

SVG_PROMPT = "SVG:"
_HEALTH_TIMEOUT_S = 90.0
_REQUEST_TIMEOUT_S = 600.0
_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
_MIME_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}
_SVG_REGEX = re.compile(r"<svg[\s\S]*?</svg>")


def free_port() -> int:
    """Returns a free localhost port for the vectorizer server."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_server(
    llama_server: str,
    model: str,
    mmproj: str,
    ngl: int,
    ctx_size: int = 32768,
) -> tuple[subprocess.Popen, int, str]:
    """Starts llama-server with the Unlimited-SVG model; waits for /health.

    Returns (process, port, log_path). The caller MUST stop the process
    (see stop_server). Raises RuntimeError with the log path if the server
    dies or never becomes healthy. The 32k context is required: ~1k vision
    tokens + up to ~16k generated SVG tokens.
    """
    for path, role in ((llama_server, "llama-server"), (model, "model"), (mmproj, "mmproj")):
        if not Path(path).exists():
            raise FileNotFoundError(f"{role} not found: {path}")

    port = free_port()
    log_handle = tempfile.NamedTemporaryFile(
        prefix="usvg_server_", suffix=".log", delete=False, mode="w"
    )
    log_path = log_handle.name
    process = subprocess.Popen(
        [
            llama_server,
            "-m", model,
            "--mmproj", mmproj,
            "--host", "127.0.0.1",
            "--port", str(port),
            "-ngl", str(ngl),
            "--ctx-size", str(ctx_size),
        ],
        stdout=log_handle,
        stderr=subprocess.STDOUT,
    )
    log_handle.close()

    start = time.monotonic()
    while time.monotonic() - start < _HEALTH_TIMEOUT_S:
        if process.poll() is not None:
            raise RuntimeError(
                f"llama-server exited early (code {process.returncode}). Log: {log_path}"
            )
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/health", timeout=2
            ) as response:
                if json.loads(response.read()).get("status") == "ok":
                    return process, port, log_path
        except (urllib.error.URLError, ConnectionError, OSError):
            pass
        time.sleep(0.5)
    stop_server(process)
    raise RuntimeError(
        f"llama-server did not become healthy within {_HEALTH_TIMEOUT_S:.0f}s. Log: {log_path}"
    )


def stop_server(process: subprocess.Popen) -> None:
    """Stops the vectorizer server and releases the VRAM."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


def extract_svg(text: str) -> str:
    """Extracts and XML-validates the first <svg>...</svg> block of `text`.

    Raises RuntimeError when no block is found or the block is not
    well-formed XML (a truncated generation is the usual cause).
    """
    match = _SVG_REGEX.search(text)
    if not match:
        raise RuntimeError(
            "No <svg>...</svg> block in the model output - raise --max-tokens "
            "if the output was truncated, or lower --temp."
        )
    svg = match.group(0)
    try:
        ElementTree.fromstring(svg)
    except ElementTree.ParseError as error:
        raise RuntimeError(
            f"Generated SVG is not well-formed XML ({error}) - the output was "
            "likely truncated: raise --max-tokens."
        ) from error
    return svg


def request_svg(
    image: str,
    port: int,
    temperature: float = 0.1,
    seed: int = 42,
    max_tokens: int = 16000,
    prompt: str = SVG_PROMPT,
) -> Dict[str, Any]:
    """Vectorizes one image through /v1/chat/completions.

    Returns {svg, tokens, truncated, encode_s, generation_s}. `truncated`
    is True when the generation hit the token budget with well-formed XML.
    """
    image_path = Path(image)
    mime = _MIME_TYPES.get(image_path.suffix.lower(), "image/png")
    data = base64.b64encode(image_path.read_bytes()).decode()
    request = {
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{data}"},
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ],
        "temperature": temperature,
        "seed": seed,
        "max_tokens": max_tokens,
    }
    call = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=json.dumps(request).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(call, timeout=_REQUEST_TIMEOUT_S) as response:
        body = json.loads(response.read())
    choice = body["choices"][0]
    svg = extract_svg(choice["message"].get("content") or "")
    timings = body.get("timings", {})
    return {
        "image": image,
        "svg": svg,
        "tokens": body.get("usage", {}).get("completion_tokens", 0),
        "truncated": choice.get("finish_reason") == "length",
        "encode_s": timings.get("prompt_ms", 0) / 1000.0,
        "generation_s": timings.get("predicted_ms", 0) / 1000.0,
    }


def render_preview(svg_path: str, png_path: str, width: int = 512) -> str:
    """Rasterizes one SVG to a PNG preview via resvg (resolution-independent)."""
    resvg = resolve_resvg()
    if not resvg:
        raise RuntimeError(
            "resvg not found - install resvg 0.50+ "
            "(https://github.com/linebender/resvg/releases, win-x64 zip) "
            "into C:\\resvg\\ or set RESVG_PATH"
        )
    run_engine(
        [resvg, "--width", str(width), str(svg_path), str(png_path)],
        check=True,
        timeout=120,
        etiquette="resvg SVG preview",
    )
    return str(png_path)


def vectorize_images(
    images: List[str],
    prompt: str = SVG_PROMPT,
    llama_server: str = DEFAULT_LLAMA_SERVER,
    model: str = DEFAULT_USVG_MODEL,
    mmproj: str = DEFAULT_USVG_MMPROJ,
    ngl: int = 99,
    temperature: float = 0.1,
    seed: int = 42,
    max_tokens: int = 16000,
) -> Dict[str, Any]:
    """Vectorizes `images` with one server session (load once, batch after).

    Returns {"items": [ {image, svg, tokens, truncated, encode_s,
    generation_s}, ... ], "server_log": path}. The server always shuts down
    before returning (VRAM released, even on error).
    """
    if not images:
        raise ValueError("No image to vectorize.")
    process, port, log_path = start_server(llama_server, model, mmproj, ngl)
    try:
        items = [
            request_svg(
                image,
                port,
                temperature=temperature,
                seed=seed,
                max_tokens=max_tokens,
                prompt=prompt,
            )
            for image in images
        ]
    finally:
        stop_server(process)
    return {"items": items, "server_log": log_path}
