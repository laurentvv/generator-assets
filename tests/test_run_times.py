#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests of core/run_times.py: per-recipe duration ledger (record, estimate, honesty rules).

Same spirit as tests/test_model_pins.py: real tmp_path files, no mocks.
"""

from core.run_times import (
    MAX_RUNS_PER_SIGNATURE,
    build_signature,
    estimate_run_duration,
    ledger_path,
    record_run_duration,
)


def test_signature_is_stable_readable_and_order_independent():
    a = build_signature("h3_ref2va", mode="ref2va", frames=22, steps=8, turbo=1, size="864x480")
    b = build_signature("h3_ref2va", turbo=1, size="864x480", steps=8, frames=22, mode="ref2va")
    assert a == b
    assert a.startswith("h3_ref2va|")
    assert "frames=22" in a and "turbo=1" in a


def test_record_then_estimate_returns_median(tmp_path):
    signature = build_signature("h3_ref2va", mode="ref2va", frames=22, steps=8, turbo=1, size="864x480")
    for elapsed in (900.0, 1100.0, 1500.0):  # median = 1100 s = 18.3 min
        record_run_duration("h3_ref2va", signature, elapsed, output_dir=str(tmp_path))
    estimation = estimate_run_duration("h3_ref2va", signature, output_dir=str(tmp_path))
    assert estimation is not None
    assert estimation["minutes"] == 18.3
    assert estimation["runs"] == 3
    assert "exact recipe" in estimation["scope"]


def test_estimate_refuses_to_extrapolate_across_recipes(tmp_path):
    signature = build_signature("h3_ref2va", mode="ref2va", frames=22, steps=8, turbo=1, size="864x480")
    record_run_duration("h3_ref2va", signature, 900.0, output_dir=str(tmp_path))
    other = build_signature("h3_ref2va", mode="ref2va", frames=22, steps=20, turbo=0, size="864x480")
    assert estimate_run_duration("h3_ref2va", other, output_dir=str(tmp_path)) is None


def test_ledger_keeps_only_recent_runs_per_signature(tmp_path):
    signature = build_signature("h3_ref2va", mode="ref2va", frames=22, steps=8, turbo=1, size="864x480")
    for elapsed in range(1, MAX_RUNS_PER_SIGNATURE + 5):  # 14 runs
        record_run_duration("h3_ref2va", signature, float(elapsed) * 60, output_dir=str(tmp_path))
    runs = estimate_run_duration("h3_ref2va", signature, output_dir=str(tmp_path))
    assert runs["runs"] == MAX_RUNS_PER_SIGNATURE
    # oldest entries aged out: median of the last 10 (5..14 min) = 9.5 min
    assert runs["minutes"] == 9.5


def test_missing_or_corrupted_ledger_yields_no_estimate_and_never_crashes(tmp_path):
    assert estimate_run_duration("h3_ref2va", "h3_ref2va|frames=22", output_dir=str(tmp_path)) is None
    corrupted = ledger_path(str(tmp_path))
    corrupted.write_text("{not json", encoding="utf-8")
    assert estimate_run_duration("h3_ref2va", "h3_ref2va|frames=22", output_dir=str(tmp_path)) is None
    # a record still heals the ledger
    record_run_duration("h3_ref2va", "h3_ref2va|frames=22", 600.0, output_dir=str(tmp_path))
    assert estimate_run_duration("h3_ref2va", "h3_ref2va|frames=22", output_dir=str(tmp_path))["minutes"] == 10.0


def test_invalid_durations_are_not_recorded(tmp_path):
    signature = build_signature("h3_ref2va", mode="fl2va", frames=22, steps=8, turbo=1, size="864x480")
    for bad in (0.0, -5.0):
        record_run_duration("h3_ref2va", signature, bad, output_dir=str(tmp_path))
    assert estimate_run_duration("h3_ref2va", signature, output_dir=str(tmp_path)) is None
