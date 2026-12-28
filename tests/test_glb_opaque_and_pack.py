#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression guards for GLB opaque materials and .blend texture packing (audit A01/A06).

- MPFB GAMEENGINE materials connect diffuse alpha to Principled BSDF Alpha,
  causing Blender's glTF exporter to emit `alphaMode: "BLEND"` on opaque body,
  clothing, teeth, tongue and eye materials (X-ray depth-sorting corruption in
  Godot / EEVEE).
- Saving .blend files without `pack_all()` breaks every texture link as soon as
  Blender upgrades (e.g. 5.2 -> 5.3).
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


def test_opaque_helper_exists_and_is_wired():
    import core.mpfb_ops as mpfb_ops

    assert hasattr(mpfb_ops, "blender_force_opaque_materials_snippet"), (
        "blender_force_opaque_materials_snippet() helper missing in core/mpfb_ops.py"
    )
    snippet = mpfb_ops.blender_force_opaque_materials_snippet()
    assert "Alpha" in snippet
    assert "OPAQUE" in snippet

    for rel in ("core/mpfb_ops.py", "workflows/outfit.py", "scripts/retexture_uv_garment.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert "blender_force_opaque_materials_snippet" in src, (
            f"{rel} does not apply opaque material fix before GLB export"
        )
        assert "pack_all" in src, f"{rel} does not pack textures before saving .blend"


def test_blender_opaque_snippet_eliminates_blend_alpha_mode(tmp_path):
    blender = trouver_blender()
    if not blender:
        pytest.skip("Blender not installed")

    import core.mpfb_ops as mpfb_ops

    glb_out = tmp_path / "opaque_check.glb"
    script = tmp_path / "run_check.py"
    snippet = mpfb_ops.blender_force_opaque_materials_snippet()
    script.write_text(
        f"""
import bpy

bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.mesh.primitive_cube_add()
obj = bpy.context.active_object
mat = bpy.data.materials.new("Human.body")
mat.use_nodes = True
nt = mat.node_tree
bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
img = bpy.data.images.new("skin_rgba", width=8, height=8, alpha=True)
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = img
nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
obj.data.materials.append(mat)

{snippet}

bpy.ops.export_scene.gltf(
    filepath=r"{str(glb_out).replace(chr(92), '/')}",
    export_format='GLB',
    use_selection=True,
    export_materials='EXPORT',
    export_yup=True,
)
""",
        encoding="utf-8",
    )
    res = subprocess.run([blender, "--background", "--python", str(script)], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    assert glb_out.is_file()
    j = _read_glb_json(glb_out)
    mats = j.get("materials", [])
    assert mats, "Expected at least one exported material"
    for m in mats:
        assert m.get("alphaMode", "OPAQUE") == "OPAQUE", (
            f"Material {m.get('name')} exported with alphaMode={m.get('alphaMode')} instead of OPAQUE"
        )
