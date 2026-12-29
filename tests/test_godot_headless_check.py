#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests of scripts/godot_headless_check.py — the error-scan contract and the
two-phase flow with an injected fake runner (no Godot binary needed).

The integration path (a real Godot run) skips gracefully unless GODOT_BIN or
`godot` resolves on PATH — the suite stays green on machines without the engine.
Pattern ported from Spiffy Asset Studio test_batch133_godot.py (MIT).
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from godot_headless_check import PROBE_MARKER, scan_for_errors, verify_project  # noqa: E402


def test_scan_for_errors_catches_script_error_despite_zero_exit():
    out = "Godot Engine v4.8.stable\nSCRIPT ERROR: invalid call to 'foo'\nDone."
    assert "SCRIPT ERROR: invalid call to 'foo'" in scan_for_errors(out)


def test_scan_for_errors_ignores_benign_output_and_warnings():
    out = "Godot Engine v4.8.stable\nWARNING: deprecated flag seen (advisory)\nPROBE_COMPLETE\n"
    assert scan_for_errors(out) == []


def test_verify_project_fails_on_error_lines_even_with_zero_exit():
    """The meta-rule from the source: a process exiting 0 that printed an error
    must still fail verification."""
    def fake_runner(args, cwd):
        if "--import" in args:
            return 0, "import done\nERROR: Could not load texture x.png\n"
        return 0, f"{PROBE_MARKER}\n"

    ok, report = verify_project("godot-fake", Path("."), runner=fake_runner)
    assert not ok
    assert "[import] rc=0, error_lines=1" in report


def test_verify_project_happy_path_requires_marker_and_clean_output():
    calls = []

    def fake_runner(args, cwd):
        calls.append(args)
        if "--import" in args:
            return 0, "importing files...\n"
        return 0, f"{PROBE_MARKER}\n"

    ok, report = verify_project("godot-fake", Path("."), runner=fake_runner)
    assert ok
    assert "VERIFIED" in report
    # Phase 2 must pass --headless, --script and --quit-after
    phase2 = calls[1]
    assert "--headless" in phase2 and "--script" in phase2 and "--quit-after" in phase2


def test_verify_project_fails_when_probe_marker_missing():
    def fake_runner(args, cwd):
        if "--import" in args:
            return 0, "ok\n"
        return 0, "script ran but printed nothing useful\n"

    ok, report = verify_project("godot-fake", Path("."), runner=fake_runner)
    assert not ok
    assert "marker=False" in report


@pytest.mark.skipif(
    not (__import__("os").environ.get("GODOT_BIN") or __import__("shutil").which("godot")),
    reason="no Godot binary (GODOT_BIN unset, not on PATH)",
)
def test_real_godot_project_verification(tmp_path):
    """Opt-in real-engine check against a minimal throwaway project."""
    import os
    import shutil as sh

    godot = os.environ.get("GODOT_BIN") or sh.which("godot")
    (tmp_path / "project.godot").write_text(
        'config_version=5\n\n[application]\nconfig/name="probe"\n',
        encoding="utf-8",
    )
    ok, report = verify_project(godot, tmp_path)
    assert ok, report
