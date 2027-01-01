# -*- coding: utf-8 -*-
"""Numeric frame-sequence verification: motion floor, loop seam, soft alpha."""

import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from core.video_verify import (
    alpha_report, contact_sheet, frame_paths, load_frames, loop_report,
    motion_report, report_ok, verify_frames,
)

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "video_verify.py"
W = 40  # sprite canvas size


def _sprite(cx, cy, radius=10, rgb=(200, 60, 30), soft=False):
    """Object-colored disc over a distinct background, like a real render."""
    yy, xx = np.mgrid[0:W, 0:W]
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    if soft:
        alpha = np.clip((radius + 2.0 - dist) / 4.0, 0, 1)
    else:
        alpha = (dist <= radius).astype(float)
    canvas = np.zeros((W, W, 4), dtype=np.uint8)
    canvas[..., 0] = 30
    canvas[..., 1] = 34
    canvas[..., 2] = 40  # background RGB, distinct from the object
    for c in range(3):
        canvas[..., c] = (alpha * rgb[c] + (1 - alpha) * canvas[..., c]).astype(np.uint8)
    canvas[..., 3] = (alpha * 255).astype(np.uint8)
    return Image.fromarray(canvas, "RGBA")


def make_set(folder, moving=True, looping=True, n=24):
    """A sprite that walks across (and back when looping) — or a dead render."""
    folder.mkdir(parents=True)
    for i in range(n):
        if moving:
            t = i / (n - 1)
            travel = t if not looping else (t if t <= 0.5 else 1 - t)
            cx = 8 + travel * (W - 16)
        else:
            cx = W // 2
        _sprite(cx, W // 2).save(folder / f"frame_{i:03d}.png")
    return frame_paths(str(folder))


def test_motion_passes_on_real_animation(tmp_path):
    paths = make_set(tmp_path / "frames", moving=True, looping=True)
    stack = load_frames(paths)
    report = motion_report(stack)
    assert report["ok"] is True and report["mean_step"] >= 1.0
    report = loop_report(stack)
    assert report["ok"] is True and report["seam"] <= report["mean_step"] * 1.5


def test_absolute_floor_rejects_dead_render(tmp_path):
    paths = make_set(tmp_path / "dead", moving=False)
    report = motion_report(load_frames(paths))
    assert report["ok"] is False
    assert report["mean_step"] < 1.0 and report["moving_frames"] == 0
    assert "static" in report["note"]


def test_loop_seam_catches_jump(tmp_path):
    paths = make_set(tmp_path / "walk", moving=True, looping=False)
    stack = load_frames(paths)
    report = loop_report(stack)
    assert report["ok"] is False and "loop" in report["note"].lower()
    assert report["seam"] > report["mean_step"] * 1.5


def test_alpha_report_soft_vs_binary(tmp_path):
    soft = tmp_path / "soft.png"
    hard = tmp_path / "hard.png"
    _sprite(W // 2, W // 2, soft=True).save(soft)
    _sprite(W // 2, W // 2, soft=False).save(hard)
    good = alpha_report(str(soft))
    bad = alpha_report(str(hard))
    assert good["ok"] is True and good["partial_alpha_px"] > 200
    assert bad["ok"] is False and "sticker" in bad["note"]


def test_contact_sheet_dual_ground(tmp_path):
    paths = make_set(tmp_path / "frames")
    out = tmp_path / "sheet.png"
    contact_sheet(paths, str(out), cols=4)
    image = Image.open(out)
    assert image.size == (4 * 144, 2 * 144)  # alpha frames get light AND dark rows


def test_opaque_frames_single_row(tmp_path):
    folder = tmp_path / "flat"
    folder.mkdir()
    for i in range(6):
        Image.new("RGB", (20, 20), (i * 30 % 255, 90, 130)).save(folder / f"f{i}.png")
    out = tmp_path / "strip.png"
    contact_sheet(frame_paths(str(folder)), str(out), cols=3)
    assert Image.open(out).size == (3 * 144, 144)


def test_verify_frames_aggregates_and_cli(tmp_path):
    paths = make_set(tmp_path / "frames")
    report = verify_frames(paths)
    assert set(report) == {"motion", "loop"} and report_ok(report)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "verify", str(tmp_path / "frames")],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "  ok" in result.stdout
    # A static folder must exit 1 through the real CLI.
    make_set(tmp_path / "dead", moving=False)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "verify", str(tmp_path / "dead")],
        capture_output=True, text=True,
    )
    assert result.returncode == 1 and "FAIL" in result.stdout
