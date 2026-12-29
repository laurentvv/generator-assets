#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Local OCR — openbmb MiniCPM-OCR-1.0 (1.3B, Apache-2.0) via llama.cpp
`llama-server`.

A 1.3B vision model specialized in document/screenshot text extraction
(text, tables, formulas, UI text). Runs on the RX 6950 XT through the Vulkan
backend like every other llama.cpp tool of the factory — measured ~4 s/page
(image encoding 2.7-3.9 s + generation ~237 t/s, Q8_0, ~2 GB VRAM).

Server-only by design: the model emits its transcription inside the thinking
block, and the request-level `reasoning_effort: "none"` (llama-server only —
the mtmd-cli exposes no reasoning flag) is what routes the text to `content`.
Measured on the validation smokes: without it, `content` comes back empty.
Pipeline USER VALIDATED 2026-10-28 — MEMORY_BANK §1.49.
"""

import base64
import json
import random
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List

from core.config import (
    DEFAULT_LLAMA_SERVER,
    DEFAULT_MINICPM_OCR_MODEL,
    DEFAULT_MINICPM_OCR_MMPROJ,
)
from core.local_server import image_mime, start_llama_server, stop_server

CONSIGNE_DEFAUT = "Transcribe all text in this image exactly, preserving layout."
_DELAI_SANTE_S = 90.0
_DELAI_PAGE_S = 240.0
# Bounded retry for transient failures (empty `content`, 5xx, transport) — ported
# from YUZU Creator Studio's StreamFailed triage (h3-creator-studio llm.py):
# llama-server occasionally returns an empty content line, and one such page used
# to kill the whole OCR batch. Backoff is jittered to avoid synchronized retries.
_PAGE_ATTEMPTS = 3
_BACKOFF_BASE_S = 2.0
_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _transcrire_page(
    image: str, consigne: str, port: int, delai_s: float
) -> Dict[str, Any]:
    """OCR of one image through /v1/chat/completions (reasoning off).

    Retries transient failures with jittered backoff (empty `content`, HTTP
    5xx, transport errors). HTTP 4xx is NOT retried — the same request would
    fail again (a too-long context lives there).
    """
    with open(image, "rb") as handle:
        donnees = base64.b64encode(handle.read()).decode()
    requete = {
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{image_mime(image)};base64,{donnees}"},
                    },
                    {"type": "text", "text": consigne},
                ],
            }
        ],
        "temperature": 0,
        "reasoning_effort": "none",
        "max_tokens": 4096,
    }
    appel = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=json.dumps(requete).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    erreur: Exception = RuntimeError("unreachable")
    for tentative in range(1, _PAGE_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(appel, timeout=delai_s) as reponse:
                corps = json.loads(reponse.read())
            message = corps["choices"][0]["message"]
            texte = (message.get("content") or "").strip()
            if texte:
                minutages = corps.get("timings", {})
                return {
                    "image": image,
                    "texte": texte,
                    "encodage_s": minutages.get("prompt_ms", 0) / 1000.0,
                    "generation_s": minutages.get("predicted_ms", 0) / 1000.0,
                }
            erreur = RuntimeError(
                f"Empty OCR output (attempt {tentative}/{_PAGE_ATTEMPTS}): "
                "reasoning_effort was not honored (server too old?) or the image "
                f"contains no text ({image})."
            )
        except urllib.error.HTTPError as exc:
            if exc.code < 500:
                raise RuntimeError(
                    f"OCR request rejected (HTTP {exc.code} {exc.reason}): {image}."
                ) from exc
            erreur = exc  # 5xx = server-side transient, retried below
        except (urllib.error.URLError, TimeoutError) as exc:
            erreur = exc
            if tentative == _PAGE_ATTEMPTS:
                raise RuntimeError(f"OCR server unreachable after {_PAGE_ATTEMPTS} attempts: {exc}") from exc
        if tentative < _PAGE_ATTEMPTS:
            time.sleep(_BACKOFF_BASE_S * tentative * random.uniform(0.5, 1.5))
    raise erreur


def executer_ocr(
    images: List[str],
    consigne: str = CONSIGNE_DEFAUT,
    llama_server: str = DEFAULT_LLAMA_SERVER,
    modele: str = DEFAULT_MINICPM_OCR_MODEL,
    mmproj: str = DEFAULT_MINICPM_OCR_MMPROJ,
    ngl: int = 99,
) -> Dict[str, Any]:
    """Runs OCR over `images` with one server session (load once, batch after).

    Returns {"pages": [ {image, texte, encodage_s, generation_s}, … ],
    "journal_serveur": path}. The server always shuts down before returning
    (VRAM released, even on error).
    """
    if not images:
        raise ValueError("No image to OCR.")
    processus, port, journal = start_llama_server(
        llama_server, modele, mmproj, ngl=ngl, log_prefix="ocr_server_", timeout=_DELAI_SANTE_S,
    )
    try:
        pages = [
            _transcrire_page(image, consigne, port, _DELAI_PAGE_S) for image in images
        ]
    finally:
        stop_server(processus)
    return {"pages": pages, "journal_serveur": journal}
