#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression guards for shape keys preservation and normal-map protection (audit A03/A10).

1. Blender's glTF exporter drops all shape keys (morph targets) when
   `export_apply=True` on any mesh that has modifiers (Armature, Mask, Solidify).
   Character/outfit exporters must use `export_apply=False`.
2. In `core/mpfb_ops.py`, procedural `ShaderNodeTexNoise` + `ShaderNodeBump`
   must NOT overwrite an already-linked skin normal map on `BSDF_PRINCIPLED`.
"""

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


def test_character_and_outfit_exporters_disable_export_apply():
    for rel in ("core/mpfb_ops.py", "workflows/outfit.py", "scripts/retexture_uv_garment.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "export_apply=True" not in src, (
            f"{rel} still uses export_apply=True which silently drops shape keys"
        )
        assert "export_apply=False" in src, f"{rel} should explicitly set export_apply=False"


def test_skin_procedural_bump_does_not_overwrite_existing_normal_map():
    src = (ROOT / "core/mpfb_ops.py").read_text(encoding="utf-8")
    idx = src.index("ShaderNodeTexNoise")
    context = src[max(0, idx - 350):idx + 250]
    assert "is_linked" in context, (
        "core/mpfb_ops.py links procedural noise bump directly to BSDF Normal without checking is_linked"
    )


def test_blender_glb_export_apply_false_preserves_shape_keys(tmp_path):
    blender = trouver_blender()
    if not blender:
        pytest.skip("Blender not installed")

    glb_out = tmp_path / "sk_preserved.glb"
    script = tmp_path / "export_sk.py"
    script.write_text(
        f"""
import bpy

bpy.ops.wm.read_homefile(use_empty=True)
mesh = bpy.data.meshes.new("Face")
mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
obj = bpy.data.objects.new("Face", mesh)
bpy.context.collection.objects.link(obj)
obj.shape_key_add(name="Basis", from_mix=False)
sk = obj.shape_key_add(name="mouthOpen", from_mix=False)
sk.data[2].co.z = 0.5
sk.data[3].co.z = 0.5
obj.modifiers.new("Solidify", "SOLIDIFY").thickness = 0.01
bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
bpy.context.view_layer.objects.active = obj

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
    res = subprocess.run([blender, "--background", "--python", str(script)], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    j = _read_glb_json(glb_out)
    m0 = j["meshes"][0]
    p0 = m0["primitives"][0]
    assert len(p0.get("targets", [])) == 1
    assert m0.get("extras", {}).get("targetNames") == ["mouthOpen"]
