#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Safety guards for Blender/MPFB scripts (audit 2026-12-28 A02/A04).

1. Calling `read_factory_settings` followed by `addon_enable("bl_ext...")`
   triggers Blender's wheel_manager.apply_action() with an empty addon list
   and can delete Python wheels of other installed extensions (.local).
2. Missing MPFB assets (eyes, eyebrows, teeth, tongue, hair, clothes) must
   raise a clear FileNotFoundError rather than being silently skipped.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MPFB_SCRIPTS_CHECKED = [
    "scripts/bake_portrait_projection.py",
    "scripts/blender_bake_projection.py",
    "scripts/blender_camera_project_face.py",
    "scripts/blender_render_marc_head.py",
    "scripts/build_complete_solid_marc.py",
    "scripts/debug_uvs.py",
    "scripts/find_exact_uvs.py",
    "scripts/inspect_makehuman_face_uvs.py",
    "scripts/makeclothes_from_mesh.py",
    "scripts/test_bake_and_render.py",
    "scripts/test_clean_render.py",
    "scripts/test_helper_before_bake.py",
    "scripts/test_helper_delete.py",
    "scripts/test_marc_clean_morphology.py",
    "scripts/test_soft_face.py",
]


def test_mpfb_safe_prologue_exists_and_is_strict():
    import core.mpfb_ops as mpfb_ops

    assert hasattr(mpfb_ops, "mpfb_safe_prologue"), "mpfb_safe_prologue() helper missing"
    code = mpfb_ops.mpfb_safe_prologue(strict=True)
    assert "read_homefile(use_empty=True)" in code
    assert "read_factory_settings" not in code
    assert "LocationService" in code
    assert "update_all_asset_lists" in code
    assert "raise RuntimeError" in code


def test_mpfb_scripts_do_not_combine_factory_settings_and_addon_enable():
    offenders = []
    for rel in MPFB_SCRIPTS_CHECKED:
        src = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        if "read_factory_settings" in src and "addon_enable" in src:
            offenders.append(rel)
    assert not offenders, (
        f"Dangerous read_factory_settings + addon_enable combination found in: {offenders}"
    )


def test_dressing_scene_does_not_reset_factory_settings():
    src = (ROOT / "core/mpfb_ops.py").read_text(encoding="utf-8")
    start = src.index("def creer_scene_personnage_habille(")
    end = src.index("def generer_rendus_personnage_mpfb(") if "def generer_rendus_personnage_mpfb(" in src else src.index("def creer_corps_personnage_mpfb(")
    body = src[start:end]
    assert "read_factory_settings" not in body, (
        "creer_scene_personnage_habille must use read_homefile(use_empty=True), not read_factory_settings"
    )


def test_creer_corps_fails_loudly_on_missing_mpfb_asset():
    src = (ROOT / "core/mpfb_ops.py").read_text(encoding="utf-8")
    start = src.index("def creer_corps_personnage_mpfb(")
    body = src[start:]
    loop_idx = body.index("for subdir, fname, atype in all_assets:")
    snippet = body[loop_idx:loop_idx + 450]
    assert "FileNotFoundError" in snippet or "raise " in snippet, (
        "Missing MPFB asset in creer_corps_personnage_mpfb is silently skipped instead of raising"
    )
