#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the `main.py --doctor` diagnostic command (< 1 min health gate)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def test_cli_parser_exposes_doctor_flag():
    import main

    args = main.construire_parseur().parse_args(["--doctor"])
    assert args.doctor is True


def test_doctor_detects_missing_mpfb_assets(tmp_path):
    from cli.doctor import check_mpfb_assets

    empty_dir = tmp_path / "mpfb_data"
    empty_dir.mkdir()
    result = check_mpfb_assets(str(empty_dir))
    assert result["ok"] is False
    assert "low-poly.mhclo" in result["detail"]


def test_doctor_passes_when_mpfb_assets_present(tmp_path):
    from cli.doctor import check_mpfb_assets

    for sub, fname in (
        ("eyes", "low-poly.mhclo"),
        ("eyebrows", "eyebrow001.mhclo"),
        ("teeth", "teeth_base.mhclo"),
        ("tongue", "tongue01.mhclo"),
    ):
        d = tmp_path / sub
        d.mkdir(parents=True, exist_ok=True)
        (d / fname).write_text("# mock mhclo\n", encoding="utf-8")

    result = check_mpfb_assets(str(tmp_path))
    assert result["ok"] is True


def test_doctor_flags_stale_blender_version_in_mpfb_pref():
    from cli.doctor import check_mpfb_pref_version_match

    res_bad = check_mpfb_pref_version_match(
        r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe",
        r"C:\Users\user\AppData\Roaming\Blender Foundation\Blender\5.2\mpfb\data",
    )
    assert res_bad["ok"] is False
    assert "5.2" in res_bad["detail"] and "5.3" in res_bad["detail"]

    res_ok = check_mpfb_pref_version_match(
        r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe",
        r"C:\Users\user\AppData\Roaming\Blender Foundation\Blender\5.3\mpfb\data",
    )
    assert res_ok["ok"] is True


def test_doctor_run_returns_structured_report(monkeypatch):
    from cli import doctor

    monkeypatch.setattr(doctor, "probe_blender_mpfb_pref", lambda _bin: (None, []))
    report = doctor.run_doctor(fast=True)
    assert "ok" in report
    assert "checks" in report
    assert isinstance(report["checks"], list)
    assert len(report["checks"]) >= 5
