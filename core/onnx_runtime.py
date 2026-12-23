#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared lazy ONNX Runtime session loader.

One process-wide session cache instead of one hand-rolled dict per module
(discipline inspired by google/GNM's LazyGNMDict, gnm/shape/gnm_test_utils.py:
a lazy loader that keeps heavy assets in memory only while needed). Sessions
are created on first use — a module stays importable on machines without
onnxruntime — and keyed by model path, so a workflow chaining DeepBump +
RIFE + segmentation never reloads the same weights twice.

Provider order: DirectML (AMD RDNA2 / any GPU) first, CPU fallback —
identical behavior to the previous per-module copies this module replaces.
"""

import threading
from typing import Dict

# Sessions live for the whole process; keyed by the caller's model path.
_SESSION_CACHE: Dict[str, object] = {}
_CACHE_LOCK = threading.Lock()


def get_onnx_session(model_path: str):
    """Returns the ONNX session for ``model_path``, creating it on first use.

    DirectML is preferred when onnxruntime-directml exposes it, CPU is always
    available as a fallback. The onnxruntime import stays function-local so
    numpy-only importers (unit tests, dry runs) never pay the DLL load.
    """
    cached = _SESSION_CACHE.get(model_path)
    if cached is not None:
        return cached

    import onnxruntime as ort

    available = ort.get_available_providers()
    preferred = []
    if "DmlExecutionProvider" in available:
        preferred.append("DmlExecutionProvider")
    if "CPUExecutionProvider" in available:
        preferred.append("CPUExecutionProvider")

    with _CACHE_LOCK:
        # Double-checked locking: a sibling thread may have won the race
        # between the first lookup and acquiring the lock.
        session = _SESSION_CACHE.get(model_path)
        if session is None:
            session = ort.InferenceSession(model_path, providers=preferred or available)
            _SESSION_CACHE[model_path] = session
    return session
