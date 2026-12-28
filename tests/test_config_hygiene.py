#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression guards for config resolvers, Blender 5.3 engine names, and UTF-8 hygiene (audit A19/A22/A23)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_music3_dir_searches_across_model_dirs():
    src = (ROOT / "core/config.py").read_text(encoding="utf-8")
    assert 'chercher_fichier_modele("MiniMax-Music3-GGUF")' in src, (
        "DEFAULT_MUSIC3_DIR must use chercher_fichier_modele so cold-stored D:\\Modeles_LLM copies are found"
    )


def test_mesh_ia_does_not_reference_removed_eevee_next():
    src = (ROOT / "core/mesh_ia.py").read_text(encoding="utf-8")
    assert "BLENDER_EEVEE_NEXT" not in src


def test_ip_adapter_has_no_utf8_mojibake():
    src = (ROOT / "workflows/ip_adapter.py").read_text(encoding="utf-8")
    assert "ðŸ" not in src
    assert "Â§" not in src


def test_readme_workflow_count_matches_registry():
    from workflows import WorkflowRegistry

    count = sum(
        1
        for name in WorkflowRegistry.list_all()
        if WorkflowRegistry.get(name).__module__.startswith("workflows.")
    )
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"**{count} autonomous workflows**" in readme, (
        f"README.md workflow count out of sync with WorkflowRegistry ({count})"
    )
