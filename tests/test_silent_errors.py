#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression guards against silent subprocess failures and dead sd-cli flags (audit A07/A17)."""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_sd_cli_ip_adapter_raises_clear_error_when_unsupported(monkeypatch, tmp_path):
    from core import diffusion

    fake_sd = tmp_path / "sd-cli.exe"
    fake_sd.write_text("", encoding="utf-8")
    fake_img = tmp_path / "ref.png"
    fake_img.write_bytes(b"png")

    # Simulate an sd-cli binary whose --help does NOT expose --ip-adapter
    # (including a substring trap `--ip-adapter-image` that must NOT false-positive)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(
            a[0], 0, stdout="--model --prompt --output --ip-adapter-image\n", stderr=""
        ),
    )
    if hasattr(diffusion, "_SD_CLI_HELP_CACHE"):
        diffusion._SD_CLI_HELP_CACHE.clear()

    with pytest.raises(RuntimeError, match="ip-adapter"):
        diffusion.generer_image_vulkan(
            prompt="test",
            sd_cli=str(fake_sd),
            sd_model=str(fake_sd),
            ip_adapter="adapter.bin",
            ip_adapter_image=str(fake_img),
            clip_vision="clip.bin",
        )


def test_mpfb_ops_verifies_returncode_and_output_files(monkeypatch, tmp_path):
    import core.mpfb_ops as mpfb_ops

    monkeypatch.setattr(mpfb_ops, "trouver_blender", lambda: str(tmp_path / "blender.exe"))

    # Case 1: stdout prints BODY_CREATED_SUCCESS, returncode is non-zero -> must fail (False)
    monkeypatch.setattr(
        mpfb_ops,
        "run_engine",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 1, stdout="BODY_CREATED_SUCCESS\n", stderr="boom"),
    )
    blend_out = tmp_path / "hero.blend"
    glb_out = tmp_path / "hero.glb"
    assert mpfb_ops.creer_corps_personnage_mpfb("hero", str(blend_out), str(glb_out)) is False

    # Case 2: returncode == 0 and stdout prints BODY_CREATED_SUCCESS, but files were NOT created -> must fail
    monkeypatch.setattr(
        mpfb_ops,
        "run_engine",
        lambda *a, **kw: subprocess.CompletedProcess(a[0], 0, stdout="BODY_CREATED_SUCCESS\n", stderr=""),
    )
    assert mpfb_ops.creer_corps_personnage_mpfb("hero", str(blend_out), str(glb_out)) is False

    # Case 3: returncode == 0 and files exist with non-zero bytes -> True
    blend_out.write_bytes(b"BLENDER")
    glb_out.write_bytes(b"glTF")
    assert mpfb_ops.creer_corps_personnage_mpfb("hero", str(blend_out), str(glb_out)) is True


def test_outfit_workflow_checks_blender_returncode_and_outputs():
    src = (ROOT / "workflows/outfit.py").read_text(encoding="utf-8")
    idx = src.index('etiquette="blender outfit"')
    after = src[idx:idx + 500]
    assert "returncode" in after, "workflows/outfit.py ignores Blender returncode"
    assert "RuntimeError" in after or "FileNotFoundError" in after, (
        "workflows/outfit.py must raise when Blender fails or GLB is missing"
    )
