#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Post-upgrade health check (`python main.py --doctor`, < 1 min, read-only).

Verifies installed tool versions, paths, MPFB data directory and stored Blender
preferences (without modifying preferences or using --factory-startup),
required anatomical MPFB assets, and core model directories.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from core.blender_ops import trouver_blender
from core.config import (
    DEFAULT_AUDIOCPP_CLI,
    DEFAULT_CLIP_L,
    DEFAULT_FFMPEG,
    DEFAULT_LLAMA_CLI,
    DEFAULT_MPFB_DATA_DIR,
    DEFAULT_SD_CLI,
    DEFAULT_SD_MODEL,
    DEFAULT_T5XXL,
    DEFAULT_VAE,
    MODEL_DIRS,
)

DEFAULT_TRELLIS_BIN = os.getenv("TRELLIS_CLI_PATH", r"C:\trellis\trellis-cli.exe")

REQUIRED_MPFB_ASSETS = (
    ("eyes", "low-poly.mhclo"),
    ("eyebrows", "eyebrow001.mhclo"),
    ("teeth", "teeth_base.mhclo"),
    ("tongue", "tongue01.mhclo"),
)


def _extract_blender_version(text: str) -> str | None:
    m = re.search(r"Blender[\s/\\]+(\d+\.\d+)", text or "", re.IGNORECASE)
    return m.group(1) if m else None


def check_binary(name: str, path: str | None, version_arg: str = "--version", blocking: bool = True) -> dict[str, Any]:
    """Checks that an executable exists and optionally reports its first version line."""
    if not path:
        return {"name": name, "ok": False, "blocking": blocking, "detail": "not found (set env override or install)"}
    p = Path(path)
    if not p.is_file() and path != "ffmpeg":
        return {"name": name, "ok": False, "blocking": blocking, "detail": f"missing binary: {path}"}
    ver = ""
    if version_arg:
        try:
            res = subprocess.run([path, version_arg], capture_output=True, text=True, timeout=10)
            out = (res.stdout or res.stderr or "").strip().splitlines()
            ver = out[0][:100] if out else ""
        except Exception as exc:
            return {"name": name, "ok": False, "blocking": blocking, "detail": f"probe failed ({exc})"}
    return {"name": name, "ok": True, "blocking": blocking, "detail": f"{path} ({ver})" if ver else path}


def check_mpfb_assets(data_dir: str) -> dict[str, Any]:
    """Verifies that critical MPFB anatomical assets exist under `data_dir`."""
    root = Path(data_dir)
    if not root.is_dir():
        return {"name": "mpfb_assets", "ok": False, "blocking": True, "detail": f"MPFB data dir not found: {data_dir}"}

    missing = []
    search_roots = [root, root / "data"]
    for subdir, fname in REQUIRED_MPFB_ASSETS:
        found = False
        for sr in search_roots:
            sub_path = sr / subdir
            if sub_path.is_dir() and any(sub_path.rglob(fname)):
                found = True
                break
        if not found:
            missing.append(f"{subdir}/{fname}")

    if missing:
        return {
            "name": "mpfb_assets",
            "ok": False,
            "blocking": True,
            "detail": f"missing under {data_dir}: {', '.join(missing)}",
        }
    return {
        "name": "mpfb_assets",
        "ok": True,
        "blocking": True,
        "detail": f"all {len(REQUIRED_MPFB_ASSETS)} core anatomical assets found under {data_dir}",
    }


def check_mpfb_pref_version_match(blender_bin: str | None, mpfb_pref_dir: str | None) -> dict[str, Any]:
    """Checks whether Blender's stored `mpfb_user_data` matches the installed Blender version."""
    if not mpfb_pref_dir:
        return {
            "name": "mpfb_pref_version",
            "ok": True,
            "blocking": False,
            "detail": "MPFB user data preference not set (uses extension default)",
        }
    b_ver = _extract_blender_version(blender_bin or "")
    p_ver = _extract_blender_version(mpfb_pref_dir)
    if b_ver and p_ver and b_ver != p_ver:
        return {
            "name": "mpfb_pref_version",
            "ok": False,
            "blocking": True,
            "detail": (
                f"stale MPFB preference points to Blender {p_ver} ({mpfb_pref_dir}) "
                f"while installed Blender is {b_ver}"
            ),
        }
    return {
        "name": "mpfb_pref_version",
        "ok": True,
        "blocking": True,
        "detail": f"MPFB preference matches Blender {b_ver or 'installed'} ({mpfb_pref_dir})",
    }


def probe_blender_mpfb_pref(blender_bin: str | None) -> tuple[str | None, list[str]]:
    """Read-only probe of Blender's stored MPFB preference and incompatible extensions.

    Uses `read_homefile(use_empty=True)` and never calls `--factory-startup` or `save_userpref()`.
    """
    if not blender_bin or not Path(blender_bin).is_file():
        return None, []

    script_code = (
        "import bpy, json\n"
        "bpy.ops.wm.read_homefile(use_empty=True)\n"
        "addon = bpy.context.preferences.addons.get('bl_ext.user_default.mpfb')\n"
        "pref_dir = getattr(addon.preferences, 'mpfb_user_data', '') if (addon and addon.preferences) else ''\n"
        "print('DOCTOR_MPFB_JSON:' + json.dumps({'mpfb_user_data': pref_dir}))\n"
    )
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
            tf.write(script_code)
            tmp_path = tf.name
        res = subprocess.run(
            [blender_bin, "--background", "--python", tmp_path],
            capture_output=True,
            text=True,
            timeout=30,
        )
        pref_dir = None
        for line in (res.stdout or "").splitlines():
            if line.startswith("DOCTOR_MPFB_JSON:"):
                pref_dir = json.loads(line[len("DOCTOR_MPFB_JSON:"):]).get("mpfb_user_data") or None
                break
        incompat = re.findall(r"Extension\s+([\w\.]+)\s+is incompatible[^\r\n]*", (res.stderr or "") + "\n" + (res.stdout or ""))
        return pref_dir, sorted(set(incompat))
    except Exception:
        return None, []
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def run_doctor(fast: bool = False) -> dict[str, Any]:
    """Runs all health checks and returns a structured report."""
    t0 = time.monotonic()
    checks: list[dict[str, Any]] = []

    blender_bin = trouver_blender()
    checks.append(check_binary("blender", blender_bin, version_arg="--version", blocking=True))
    checks.append(check_binary("sd-cli", DEFAULT_SD_CLI, version_arg="", blocking=True))
    checks.append(check_binary("audiocpp_cli", DEFAULT_AUDIOCPP_CLI, version_arg="", blocking=True))
    checks.append(check_binary("ffmpeg", DEFAULT_FFMPEG, version_arg="-version", blocking=True))
    checks.append(check_binary("llama-cli", DEFAULT_LLAMA_CLI, version_arg="", blocking=False))
    checks.append(check_binary("trellis-cli", DEFAULT_TRELLIS_BIN, version_arg="", blocking=False))

    checks.append(check_mpfb_assets(DEFAULT_MPFB_DATA_DIR))

    if not fast and blender_bin:
        pref_dir, incompat = probe_blender_mpfb_pref(blender_bin)
        checks.append(check_mpfb_pref_version_match(blender_bin, pref_dir))
        checks.append(
            {
                "name": "blender_extensions",
                "ok": not incompat,
                "blocking": False,
                "detail": (
                    f"incompatible extensions: {', '.join(incompat)}"
                    if incompat
                    else "no incompatible extensions reported on startup"
                ),
            }
        )

    existing_model_dirs = [d for d in MODEL_DIRS if os.path.isdir(d)]
    checks.append(
        {
            "name": "model_dirs",
            "ok": bool(existing_model_dirs),
            "blocking": True,
            "detail": f"available: {', '.join(existing_model_dirs)}" if existing_model_dirs else f"none found in {MODEL_DIRS}",
        }
    )

    core_models = {
        "sd_model": DEFAULT_SD_MODEL,
        "clip_l": DEFAULT_CLIP_L,
        "t5xxl": DEFAULT_T5XXL,
        "vae": DEFAULT_VAE,
    }
    missing_models = [f"{k} ({v})" for k, v in core_models.items() if not os.path.exists(v)]
    checks.append(
        {
            "name": "core_diffusion_models",
            "ok": not missing_models,
            "blocking": True,
            "detail": "all 4 core diffusion weights present" if not missing_models else f"missing: {', '.join(missing_models)}",
        }
    )

    elapsed = round(time.monotonic() - t0, 2)
    blocking_failures = [c for c in checks if c["blocking"] and not c["ok"]]
    warnings = [c for c in checks if not c["blocking"] and not c["ok"]]
    return {
        "ok": len(blocking_failures) == 0,
        "elapsed_s": elapsed,
        "blocking_failures": len(blocking_failures),
        "warnings": len(warnings),
        "checks": checks,
    }


def print_doctor_report(report: dict[str, Any]) -> None:
    """Formats and prints the doctor report for CLI users."""
    print(f"\n🩺 Generator Assets Doctor ({report['elapsed_s']} s)")
    print("=" * 64)
    for c in report["checks"]:
        icon = "✅" if c["ok"] else ("❌" if c["blocking"] else "⚠️")
        print(f"  {icon} {c['name']:24s} : {c['detail']}")
    print("=" * 64)
    if report["ok"]:
        print(f"✅ Doctor OK ({report['warnings']} warning(s)).\n")
    else:
        print(
            f"❌ Doctor FAILED: {report['blocking_failures']} blocking issue(s), "
            f"{report['warnings']} warning(s).\n"
        )
