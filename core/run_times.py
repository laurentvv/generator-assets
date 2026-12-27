#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Per-recipe run-duration ledger — calibrated time estimates for heavy workflows.

Pattern ported from YUZU Creator Studio (h3-creator-studio v3.8.2,
studio/estimate.py `timing_of` + creator_agent/yuzu_agent/estimates.py,
Apache-2.0): every completed heavy run records its wall duration keyed by the
EXACT generation recipe; the next run of the same recipe is estimated by the
median of past measurements on this PC.

Honesty rules kept from the source:
- only exact signature matches are used — never extrapolate across recipes
  ("numbers estimated under different settings are lies", estimates.py);
- the estimate carries its own scope line (wall clock of past runs; excludes
  the system-load pre-check and reference extraction);
- no calibration data → the caller falls back to a declared hardware landmark
  instead of inventing a number.

The ledger is a small JSON file under the output directory (atomic writes:
tmp file + os.replace, same crash-safety as core/model_pins.py).
"""

from __future__ import annotations

import json
import os
import statistics
import time
from pathlib import Path
from typing import Any, Dict, Optional

from core.config import DEFAULT_OUTPUT_DIR

LEDGER_FILENAME = "run_times.json"
MAX_RUNS_PER_SIGNATURE = 10
SCOPE_ESTIMATION = (
    "wall clock of past runs of this exact recipe on this PC; "
    "excludes the system-load pre-check and reference extraction"
)


def build_signature(workflow: str, **params: Any) -> str:
    """Builds the stable, human-readable recipe key for a run.

    Example: `h3_ref2va|frames=22|mode=ref2va|size=864x480|steps=8|turbo=1`
    (keys sorted, so callers can pass params in any order).
    """
    parts = [workflow] + [f"{key}={params[key]}" for key in sorted(params)]
    return "|".join(parts)


def ledger_path(output_dir: Optional[str] = None) -> Path:
    return Path(output_dir or DEFAULT_OUTPUT_DIR) / LEDGER_FILENAME


def _load(ledger_file: Path) -> Dict[str, Any]:
    try:
        with open(ledger_file, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}  # missing or corrupted ledger = no calibration, never a crash


def _save(ledger_file: Path, data: Dict[str, Any]) -> None:
    ledger_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = ledger_file.with_name(ledger_file.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ledger_file)


def record_run_duration(
    workflow: str,
    signature: str,
    elapsed_s: float,
    *,
    output_dir: Optional[str] = None,
) -> None:
    """Records one completed run's wall duration under its recipe signature.

    Keeps only the last `MAX_RUNS_PER_SIGNATURE` entries per signature so the
    estimate tracks the current binary/hardware state (build flips change the
    real duration — old landmarks must age out).
    """
    if not elapsed_s or elapsed_s <= 0:
        return
    ledger_file = ledger_path(output_dir)
    data = _load(ledger_file)
    runs: list = data.get(signature) or []
    runs.append({"elapsed_s": round(float(elapsed_s), 1), "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    data[signature] = runs[-MAX_RUNS_PER_SIGNATURE:]
    _save(ledger_file, data)


def estimate_run_duration(
    workflow: str,
    signature: str,
    *,
    output_dir: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Estimates the next run's duration from past runs of the SAME recipe.

    Returns None when no local calibration exists for this exact signature
    (the caller then states its hardware landmark explicitly instead).
    """
    ledger_file = ledger_path(output_dir)
    runs = [r for r in (_load(ledger_file).get(signature) or []) if r.get("elapsed_s", 0) > 0]
    if not runs:
        return None
    median_s = statistics.median(r["elapsed_s"] for r in runs)
    return {
        "minutes": round(median_s / 60.0, 1),
        "runs": len(runs),
        "scope": SCOPE_ESTIMATION,
    }
