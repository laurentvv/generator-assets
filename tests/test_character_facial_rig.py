#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for MPFB facial expressions, eyelashes, and high-poly eyes (audit A11/A12)."""

import json
import struct
import subprocess
from pathlib import Path

import pytest

from core.blender_ops import trouver_blender

ROOT = Path(__file__).resolve().parent.parent


def _read_glb_json(path: Path) -> dict:
    data = path.read_bytes()
    clen, _ = struct.unpack("<II", data[12:20])
    return json.loads(data[20:20 + clen].decode("utf-8"))


def test_facial_expressions_helper_exists_and_is_wired():
    import core.mpfb_ops as mpfb_ops

    assert hasattr(mpfb_ops, "DEFAULT_FACIAL_EXPRESSIONS")
    assert hasattr(mpfb_ops, "blender_load_facial_expressions_snippet")
    for key in ("mouth-open", "eye-left-closure", "eye-right-closure", "mouth-corner-puller"):
        assert key in mpfb_ops.DEFAULT_FACIAL_EXPRESSIONS

    snippet = mpfb_ops.blender_load_facial_expressions_snippet()
    assert "TargetService.load_target" in snippet
    assert "FileNotFoundError" in snippet

    src = (ROOT / "core/mpfb_ops.py").read_text(encoding="utf-8")
    assert "eyelashes01.mhclo" in src
    assert "blender_load_facial_expressions_snippet" in src


def test_live_mpfb_facial_expressions_and_eyelashes_export_to_glb(tmp_path):
    blender = trouver_blender()
    if not blender:
        pytest.skip("Blender not installed")

    import core.mpfb_ops as mpfb_ops

    glb_out = tmp_path / "facial_rig.glb"
    script = tmp_path / "build_face.py"
    prologue = mpfb_ops.mpfb_safe_prologue(strict=True)
    expr_snippet = mpfb_ops.blender_load_facial_expressions_snippet()
    opaque_snippet = mpfb_ops.blender_force_opaque_materials_snippet()

    script.write_text(
        f"""
import bpy, sys
{prologue}
_find = lambda end: next(sys.modules[m] for m in list(sys.modules) if m.endswith(end))
HumanService = _find("mpfb.services.humanservice").HumanService
AssetService = _find("mpfb.services.assetservice").AssetService
TargetService = _find("mpfb.services.targetservice").TargetService

human = HumanService.create_human()
{expr_snippet}

for subdir, fname, atype in [
    ("eyes", "low-poly.mhclo", "Eyes"),
    ("eyelashes", "eyelashes01.mhclo", "Eyelashes"),
    ("teeth", "teeth_base.mhclo", "Teeth"),
    ("tongue", "tongue01.mhclo", "Tongue"),
]:
    p = AssetService.find_asset_absolute_path(fname, asset_subdir=subdir)
    if not p:
        raise FileNotFoundError(f"Missing {{subdir}}/{{fname}}")
    HumanService.add_mhclo_asset(p, human, asset_type=atype, material_type="GAMEENGINE")

{opaque_snippet}
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(
    filepath=r"{str(glb_out).replace(chr(92), '/')}",
    export_format='GLB',
    use_selection=True,
    export_apply=False,
    export_materials='EXPORT',
    export_yup=True,
)
""",
        encoding="utf-8",
    )
    res = subprocess.run([blender, "--background", "--python", str(script)], capture_output=True, text=True, timeout=90)
    assert res.returncode == 0, res.stderr or res.stdout
    assert glb_out.is_file() and glb_out.stat().st_size > 0

    j = _read_glb_json(glb_out)
    all_target_names = set()
    for m in j.get("meshes", []):
        all_target_names.update(m.get("extras", {}).get("targetNames", []))
    for expr in mpfb_ops.DEFAULT_FACIAL_EXPRESSIONS:
        assert expr in all_target_names, f"Expression '{expr}' missing from exported GLB morph targets"

    mesh_names = [m.get("name", "").lower() for m in j.get("meshes", [])]
    assert any("eyelash" in n for n in mesh_names), f"Eyelashes mesh missing from GLB: {mesh_names}"
