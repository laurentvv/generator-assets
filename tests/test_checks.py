# -*- coding: utf-8 -*-
"""Deterministic artifact self-checks: rows, gates, atomic report.json."""

from pathlib import Path

import pytest

from core.checks import Checks, format_rows, load


def test_rows_summary_and_gate(tmp_path: Path):
    checks = Checks(artifact="render.png", meta={"frames": 48})
    checks.add("non-empty", True, "", frames=48)
    checks.add("loop seam", False, "seam above 1.5x mean step", seam=12.5, mean_step=3.1)
    summary = checks.summary()
    assert summary["passed"] == 1 and summary["failed"] == 1
    assert summary["checks"][1]["values"]["seam"] == 12.5
    with pytest.raises(ValueError, match="loop seam"):
        checks.assert_all()
    checks.rows[1]["pass"] = True  # repaired
    checks.assert_all()


def test_save_load_atomic(tmp_path: Path):
    path = str(tmp_path / "report.json")
    checks = Checks(artifact="a.png")
    checks.add("ok check", True, "", x=1)
    checks.save(path)
    assert not Path(path + ".tmp").exists()
    report = load(path)
    assert report["artifact"] == "a.png" and report["checks"][0]["pass"] is True
    lines = format_rows(report)
    assert lines[0].startswith("  ok")
    assert "x 1" in lines[0]


def test_format_rows_dump_values_on_failure():
    checks = Checks()
    checks.add("bad", False, "why it failed", mean_step=0.2)
    lines = format_rows(checks.summary())
    assert lines[0] == "  FAIL  bad — why it failed"
    assert lines[1] == "          mean_step: 0.2"


def test_load_rejects_missing(tmp_path: Path):
    with pytest.raises(OSError):
        load(str(tmp_path / "missing.json"))
