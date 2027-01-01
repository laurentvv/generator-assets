#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for the reference-framing helpers (cover-crop, grid snapping).

Helpers ported from microsoft/TRELLIS.3 trellis3/utils/image_utils.py (MIT,
/pepites 2027-01-01) and wired into the miniature / prepa_i2v workflows:
- `taille_rectangulaire`: aspect-preserving target size snapped to an encoder
  patch grid (Wan/LTX/H3 want multiples of 32);
- `recadrer_couverture`: centered cover-crop without distortion.
"""

import pytest
from PIL import Image

from core.config import CADRAGE_INSTRUCTIONS
from core.image_ops import recadrer_couverture, taille_rectangulaire
from workflows.prepa_i2v import _dimensions_cibles


# ============================================================================
# taille_rectangulaire
# ============================================================================
def test_snap_16_9_at_832_gives_the_h3_grid():
    # 16:9 at 832 -> (832, 480), the video-encoder grid, not 832x468.
    assert taille_rectangulaire((16, 9), 832, multiple=32) == (832, 480)


def test_snap_square_is_identity():
    assert taille_rectangulaire((1, 1), 512, multiple=32) == (512, 512)


def test_snap_stays_within_one_step_of_the_exact_ratio():
    w, h = taille_rectangulaire((3000, 2000), 1024, multiple=32)
    assert w == 1024
    exact_h = 1024 * 2000 / 3000
    assert abs(h - exact_h) <= 32


def test_snap_sides_are_always_multiples():
    for taille_source in ((16, 9), (3, 2), (21, 9), (623, 1017)):
        w, h = taille_rectangulaire(taille_source, 768, multiple=32)
        assert w % 32 == 0 and h % 32 == 0
        assert w >= 32 and h >= 32


def test_snap_rejects_unaligned_long_side():
    with pytest.raises(ValueError):
        taille_rectangulaire((16, 9), 900, multiple=32)


def test_snap_rejects_degenerate_inputs():
    with pytest.raises(ValueError):
        taille_rectangulaire((0, 9), 832, multiple=32)      # zero dimension
    with pytest.raises(ValueError):
        taille_rectangulaire((16, 9), 32, multiple=0)       # multiple must be > 0
    with pytest.raises(ValueError):
        taille_rectangulaire((16, 9), 16, multiple=32)      # below one step


# ============================================================================
# recadrer_couverture
# ============================================================================
def test_cover_wide_source_keeps_target_size_and_rgb():
    img = Image.new("RGB", (2000, 500), (10, 20, 30))
    out = recadrer_couverture(img, (640, 360))
    assert out.size == (640, 360)
    assert out.mode == "RGB"


def test_cover_tall_source_keeps_target_size():
    img = Image.new("RGB", (500, 2000))
    assert recadrer_couverture(img, (720, 1280)).size == (720, 1280)


def test_cover_centers_on_the_source_middle():
    # Blue canvas, red band centered horizontally: the crop must keep the band.
    img = Image.new("RGB", (1000, 400), (0, 0, 255))
    for x in range(400, 600):
        for y in range(400):
            img.putpixel((x, y), (255, 0, 0))
    out = recadrer_couverture(img, (400, 400))
    centre = out.getpixel((200, 200))
    assert centre[0] > centre[2]  # red dominates at the center, not blue


def test_cover_rejects_degenerate_target():
    img = Image.new("RGB", (100, 100))
    with pytest.raises(ValueError):
        recadrer_couverture(img, (0, 100))
    with pytest.raises(ValueError):
        recadrer_couverture(img, (-64, 100))
    with pytest.raises(ValueError):
        recadrer_couverture(img, (64.5, 100))


# ============================================================================
# prepa_i2v wiring (_dimensions_cibles)
# ============================================================================
def test_dimensions_cibles_default_behavior_unchanged():
    source = Image.new("RGB", (100, 50))
    assert _dimensions_cibles("16:9", source, 832) == (832, 468)


def test_dimensions_cibles_with_align_snaps_to_grid():
    source = Image.new("RGB", (100, 50))
    assert _dimensions_cibles("16:9", source, 832, multiple=32) == (832, 480)
    assert _dimensions_cibles("9:16", source, 480, multiple=32) == (256, 480)


# ============================================================================
# config: 3D-input framings (TRELLIS.3-derived)
# ============================================================================
def test_cadrage_3d_entries_present_and_non_empty():
    for cle in ("mesh3d", "3d_detail"):
        cadrage = CADRAGE_INSTRUCTIONS.get(cle)
        assert cadrage, f"missing {cle} framing in CADRAGE_INSTRUCTIONS"
        assert len(cadrage) > 20


def test_cadrage_3d_keeps_lighting_explicit():
    # TRELLIS.3 conditioning pattern: geometry/proportions stated apart from
    # texture/lighting — both framings mention light explicitly.
    assert "light" in CADRAGE_INSTRUCTIONS["mesh3d"]
    assert "light" in CADRAGE_INSTRUCTIONS["3d_detail"]
