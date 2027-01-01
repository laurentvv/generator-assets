# -*- coding: utf-8 -*-
"""Close-up discipline: quadrant crops at 4x, labeled moments strip, blanks."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from core.closeups import closeup_report, crop_grid, moments_strip, quad_regions

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "closeups.py"


def make_image(path, blank_quadrant=None, size=(80, 60)):
    """Four quadrants with distinct gradients; one can be flat (blank)."""
    array = np.zeros((size[1], size[0], 3), dtype=np.uint8)
    marks = {
        "topleft": (0, 0, (220, 40, 40)),
        "topright": (1, 0, (40, 220, 60)),
        "bottomleft": (0, 1, (60, 80, 230)),
        "bottomright": (1, 1, (230, 210, 50)),
    }
    for name, (qx, qy, color) in marks.items():
        x0, y0 = qx * size[0] // 2, qy * size[1] // 2
        x1, y1 = (qx + 1) * size[0] // 2, (qy + 1) * size[1] // 2
        block = np.zeros((y1 - y0, x1 - x0, 3), dtype=np.uint8)
        base = np.array(color) if blank_quadrant != name else np.array((128, 128, 128))
        if blank_quadrant == name:
            block[:] = base  # truly flat: zero contrast
        else:
            ramp = np.linspace(0.6, 1.0, x1 - x0)
            block[:] = (base * ramp[None, :, None]).astype(np.uint8)
        array[y0:y1, x0:x1] = block
    Image.fromarray(array).save(path)
    return Image.open(path)


def test_quad_regions_geometry():
    regions = quad_regions(80, 60)
    assert len(regions) == 4 and {r[0] for r in regions} == {"topleft", "topright", "bottomleft", "bottomright"}
    (name, cx, cy, w, h) = regions[0]
    assert w == 36 and h == 27  # 45% of each axis


def test_crop_grid_writes_scaled_crops(tmp_path):
    image = tmp_path / "render.png"
    make_image(image)
    written = crop_grid(str(image), str(tmp_path / "crops"))
    assert len(written) == 4
    crop = Image.open(written[0])
    assert crop.size == (36 * 4, 27 * 4)  # 4x zoom
    assert all("_zoom_" in p for p in written)


def test_crop_grid_rejects_collapsing_region(tmp_path):
    image = tmp_path / "tiny.png"
    Image.new("RGB", (6, 4), (10, 10, 10)).save(image)
    with pytest.raises(ValueError, match="collapses"):
        crop_grid(str(image), str(tmp_path / "crops"), regions=[("bad", 3, 2, 2, 1)])


def test_closeup_report_flags_blank_quadrant(tmp_path):
    image = tmp_path / "render.png"
    make_image(image, blank_quadrant="topright")
    rows = closeup_report(str(image), quad_regions(80, 60))
    blanks = {r["name"] for r in rows if r["blank"]}
    assert blanks == {"topright"}
    assert "topleft" not in blanks


def test_moments_strip_labeled(tmp_path):
    folder = tmp_path / "frames"
    folder.mkdir()
    for i in range(16):
        Image.new("RGB", (30, 30), (i * 15 % 255, 60, 120)).save(folder / f"f{i:02d}.png")
    paths = sorted(folder.glob("*.png"))
    out = tmp_path / "strip.png"
    moments_strip([str(p) for p in paths], str(out), cols=8)
    assert Image.open(out).size == (8 * 144, 144)
    out2 = tmp_path / "strip_t.png"
    moments_strip([str(p) for p in paths], str(out2), cols=8,
                  times=[i / 24.0 for i in range(16)], fps=24.0)
    assert Image.open(out2).size == (8 * 144, 144)


def test_cli_crops_and_strip(tmp_path):
    image = tmp_path / "render.png"
    make_image(image)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "crops", str(image), "--out", str(tmp_path / "crops")],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert len(list((tmp_path / "crops").glob("*.png"))) == 4
    folder = tmp_path / "frames"
    folder.mkdir()
    for i in range(10):
        Image.new("RGB", (24, 24), (i * 20 % 255, 10, 200)).save(folder / f"f{i}.png")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "strip", str(folder), "--out", str(tmp_path / "s.png")],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "s.png").is_file()
