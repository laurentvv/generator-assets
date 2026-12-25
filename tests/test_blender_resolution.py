#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Blender/MPFB resolution must track installed versions, not a hardcoded list.

The "Blender 4.0…5.2" enumeration went stale at the 5.2→5.3 upgrade (2026-11-10)
and silently disabled every Blender workflow — audit P0, 2026-12-25. These tests
pin the glob-based resolver against that whole class of regression."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import config  # noqa: E402
from core.blender_ops import trouver_blender  # noqa: E402
from core.config import blender_candidates  # noqa: E402


def _make_install(root: Path, versions: tuple) -> None:
    for version in versions:
        folder = root / f"Blender {version}"
        folder.mkdir(parents=True)
        (folder / "blender.exe").write_text("", encoding="utf-8")


def test_env_override_comes_first(monkeypatch, tmp_path):
    exe = tmp_path / "my-blender.exe"
    exe.write_text("", encoding="utf-8")
    monkeypatch.setenv("BLENDER_PATH", str(exe))
    assert blender_candidates()[0] == str(exe)


def test_newest_installed_version_wins(monkeypatch, tmp_path):
    _make_install(tmp_path, ("4.5", "5.1", "5.3"))
    monkeypatch.setattr(config, "BLENDER_INSTALL_ROOTS", (str(tmp_path),))
    monkeypatch.delenv("BLENDER_PATH", raising=False)
    resolved = trouver_blender()
    assert resolved is not None and "5.3" in resolved


def test_mpfb_data_dir_tracks_latest_version(monkeypatch, tmp_path):
    for version in ("5.2", "5.3"):
        data = tmp_path / f"Blender {version}" / "mpfb" / "data" / "data"
        data.mkdir(parents=True)
    monkeypatch.setattr(config, "BLENDER_CONFIG_ROOT", str(tmp_path))
    monkeypatch.delenv("MPFB_DATA_DIR", raising=False)
    assert "Blender 5.3" in config.mpfb_data_dir()


def test_mpfb_env_override_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("MPFB_DATA_DIR", str(tmp_path / "custom"))
    assert config.mpfb_data_dir() == str(tmp_path / "custom")


def test_real_machine_resolves_installed_blender():
    """On the production machine, the resolver must find the installed Blender."""
    resolved = trouver_blender()
    assert resolved is not None, "no Blender found: env, PATH and install globs all empty"
