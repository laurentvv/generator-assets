#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for CPU-only Godot 4 sprite-sheet post-processing and QA."""

import numpy as np
import pytest
from PIL import Image, ImageDraw

from core.sprite_postprocess import (
    clean_rgba_halo,
    compute_spritesheet_qa,
    register_frames_constant_scale,
)


def _make_sprite(size: int, box: tuple[int, int, int, int], color=(40, 120, 200, 255)) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle(box, fill=color)
    return img


def test_register_frames_constant_scale_aligns_bottom_and_preserves_ratio():
    # Two frames of different heights placed at different offsets
    f1 = _make_sprite(128, (10, 10, 50, 90))   # 40x80
    f2 = _make_sprite(128, (70, 50, 110, 90))  # 40x40 (half height)

    out = register_frames_constant_scale([f1, f2], cell_size=100, margin_ratio=0.05, anchor="bottom")
    assert len(out) == 2
    assert all(img.size == (100, 100) for img in out)

    qa = compute_spritesheet_qa(out)
    # Horizontal centers and bottom ground lines should match closely
    assert qa["max_center_x_drift_px"] <= 1.0
    assert qa["max_bottom_y_drift_px"] <= 1.0
    # Relative height ratio (~2.0) is preserved because scale is constant across frames
    assert 1.8 <= qa["scale_variance_ratio"] <= 2.2


def test_register_frames_handles_empty_frames():
    empty = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    out = register_frames_constant_scale([empty, empty], cell_size=64)
    assert len(out) == 2
    qa = compute_spritesheet_qa(out)
    assert qa["empty_frames"] == [0, 1]
    assert qa["ok"] is False


def test_clean_rgba_halo_decontaminates_white_fringe_and_removes_dust():
    arr = np.zeros((16, 16, 4), dtype=np.uint8)
    # Solid dark-blue interior
    arr[5:11, 5:11] = [20, 40, 180, 255]
    # White semi-transparent halo pixel adjacent to interior
    arr[5, 4] = [255, 255, 255, 128]
    # Near-transparent dust pixel
    arr[1, 1] = [255, 255, 255, 8]

    cleaned = clean_rgba_halo(Image.fromarray(arr, mode="RGBA"), alpha_threshold=16, halo_strength=0.9)
    out = np.asarray(cleaned)

    # Dust pixel zeroed
    assert tuple(out[1, 1]) == (0, 0, 0, 0)
    # Interior pixel untouched
    assert tuple(out[7, 7]) == (20, 40, 180, 255)
    # White halo pixel pulled strongly toward dark-blue neighbor while keeping alpha=128
    assert out[5, 4, 3] == 128
    assert out[5, 4, 0] < 60  # R dropped from 255 toward 20
    assert out[5, 4, 2] > 160  # B stayed high


def test_compute_spritesheet_qa_detects_foot_slide():
    f1 = _make_sprite(128, (20, 20, 60, 100))
    f2 = _make_sprite(128, (50, 20, 90, 100))  # shifted 30px right

    qa = compute_spritesheet_qa([f1, f2], max_drift_warn_px=8.0)
    assert qa["max_center_x_drift_px"] == 30.0
    assert qa["ok"] is False
    assert any("foot-slide" in w for w in qa["warnings"])


def test_register_frames_invalid_args():
    with pytest.raises(ValueError):
        register_frames_constant_scale([Image.new("RGBA", (16, 16))], cell_size=0)
    with pytest.raises(ValueError):
        register_frames_constant_scale([Image.new("RGBA", (16, 16))], cell_size=32, anchor="top")
