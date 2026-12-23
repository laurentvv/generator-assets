#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Invariant tests for the pure-NumPy/PIL cores (no engine, no model, no GPU).

Testing discipline ported from google/GNM's shape test suite
(gnm/shape/gnm_numpy_test.py): multi-axis parametrization, property-style
invariants on tiny synthetic inputs, and numerically justified tolerances
(exact equality where the math guarantees bit-identical results, tight
allclose otherwise) — instead of hand-copied golden values.
"""

import math
from typing import List

import numpy as np
import pytest
from PIL import Image

from core.autotile_builder import CONFIGS_47_TUILES, _creer_masque_tuile_3x3
from core.interpolation import _pad_image_tensor
from core.pbr_deep import _creer_fenetre_hanning_2d
from workflows.rpg_portrait import assembler_grille_portraits


# ------------------------------------------------------- pbr_deep: hanning


@pytest.mark.parametrize("taille", [4, 32, 64, 128, 129, 256])
def test_hanning_window_shape_and_floor(taille):
    window = _creer_fenetre_hanning_2d(taille)
    assert window.shape == (taille, taille)
    # The clamp floor is exact: np.hanning endpoints are 0.0, so at least one
    # cell sits exactly on the 1e-4 clamp for every size >= 2.
    assert window.min() >= 1e-4
    assert float(window.min()) == pytest.approx(1e-4, abs=1e-9)


@pytest.mark.parametrize("taille", [32, 64, 129])
def test_hanning_window_symmetry(taille):
    # np.outer(w, w) with a symmetric 1D window: flips are bit-identical,
    # so exact equality (not allclose) is the correct bar here.
    window = _creer_fenetre_hanning_2d(taille)
    assert (window == window[::-1, :]).all()
    assert (window == window[:, ::-1]).all()
    assert window.max() >= 0.99  # peak stays ~1.0 (2-sample plateau on even sizes)


# ------------------------------------------------- interpolation: pad tensor


@pytest.mark.parametrize("multiple", [8, 32])
@pytest.mark.parametrize("h, w", [(1, 1), (31, 33), (32, 64), (33, 100), (100, 33)])
def test_pad_image_tensor_dims_and_content(h, w, multiple):
    tensor = np.arange(h * w, dtype=np.float32).reshape(1, 1, h, w)
    padded, out_h, out_w = _pad_image_tensor(tensor, multiple)

    assert out_h == h and out_w == w  # returned dims are the ORIGINAL ones
    assert padded.shape[2] % multiple == 0
    assert padded.shape[3] % multiple == 0
    assert padded.shape[2] >= h and padded.shape[3] >= w
    # Original content must survive byte-identical (no resampling happens).
    assert (padded[:, :, :h, :w] == tensor).all()


@pytest.mark.parametrize("h, w", [(31, 33), (33, 100)])
def test_pad_image_tensor_edge_replication(h, w):
    tensor = np.arange(2 * h * w, dtype=np.float32).reshape(1, 2, h, w)
    padded, _, _ = _pad_image_tensor(tensor, 32)
    pad_h, pad_w = padded.shape[2] - h, padded.shape[3] - w
    # mode="edge": padded rows replicate the last row, padded cols the last
    # col. Both comparisons stay inside the ORIGINAL extent (rows bounded to
    # the original width, cols to the original height) — the padded regions
    # span the full padded size, which would not broadcast.
    if pad_h:
        assert (padded[:, :, h:, :w] == tensor[:, :, -1:, :]).all()
    if pad_w:
        assert (padded[:, :, :h, w:] == tensor[:, :, :, -1:]).all()


def test_pad_image_tensor_already_padded():
    tensor = np.zeros((1, 1, 32, 64), dtype=np.float32)
    padded, out_h, out_w = _pad_image_tensor(tensor, 32)
    assert padded.shape == tensor.shape
    assert (out_h, out_w) == (32, 64)


# ---------------------------------------------------- autotile: 3x3 tile mask


def _config_by_index(index: int) -> tuple:
    return CONFIGS_47_TUILES[index]


@pytest.mark.parametrize("tile_size", [64, 128])
@pytest.mark.parametrize("config_index", [0, 1, 2, 3, 46])
def test_tile_mask_geometry(tile_size, config_index):
    """Every canonical tile keeps an exact-size L mask with a full center."""
    mask = _creer_masque_tuile_3x3(_config_by_index(config_index), tile_size=tile_size)
    assert mask.mode == "L"
    assert mask.size == (tile_size, tile_size)
    # Interior is always foreground: side/corner cuts stay within demi//2,
    # far from the center pixel for every one of the 47 configurations.
    assert mask.getpixel((tile_size // 2, tile_size // 2)) == 255


def test_tile_mask_full_config_is_solid():
    full = _creer_masque_tuile_3x3(_config_by_index(0), tile_size=128)
    assert full.getextrema() == (255, 255)  # nothing to cut, blur keeps 255


def test_tile_mask_isolated_islet_has_background_border():
    islet = _creer_masque_tuile_3x3(_config_by_index(1), tile_size=128)
    lo, _ = islet.getextrema()
    # GaussianBlur radius = max(1, 128//32) = 4 cannot lift the outer rows
    # (17 px of zeros) above a clearly-background level.
    assert lo < 32


@pytest.mark.parametrize("missing_side_pixel, neighbors", [
    ((2, 64), (1, 1, 1, 1, 1, 1, 1, 0)),  # left missing
    ((64, 2), (1, 0, 1, 1, 1, 1, 1, 1)),  # top missing
    ((125, 64), (1, 1, 1, 0, 1, 1, 1, 1)),  # right missing
    ((64, 125), (1, 1, 1, 1, 1, 0, 1, 1)),  # bottom missing
])
def test_tile_mask_side_cut_semantics(missing_side_pixel, neighbors):
    mask = _creer_masque_tuile_3x3(neighbors, tile_size=128)
    x, y = missing_side_pixel
    assert mask.getpixel((x, y)) < 32  # the cut side reads as background
    # The opposite border stays untouched (blur reach ~3*4 px stays local).
    opposite = (128 - 1 - x, y) if x != 64 else (x, 128 - 1 - y)
    assert mask.getpixel(opposite) == 255


# --------------------------------------- rpg_portrait: portrait grid layout


def _solid_portrait(size: int, rgb: tuple) -> Image.Image:
    img = Image.new("RGBA", (size, size), rgb + (255,))
    img.putpixel((0, 0), (9, 9, 9, 255))  # marker pixel to track paste origin
    return img


@pytest.mark.parametrize("cols", [2, 3, 4])
@pytest.mark.parametrize("count", [1, 2, 5, 7])
def test_portrait_grid_layout(count, cols):
    portraits: List[Image.Image] = [_solid_portrait(16, (10 * i, 20, 30)) for i in range(count)]
    grid = assembler_grille_portraits(portraits, colonnes=cols)

    rows = math.ceil(count / cols)
    assert grid.mode == "RGBA"
    assert grid.size == (16 * cols, 16 * rows)
    # Each tile origin carries its portrait's marker pixel: pastes are exact.
    for idx in range(count):
        x = (idx % cols) * 16
        y = (idx // cols) * 16
        assert grid.getpixel((x, y)) == (9, 9, 9, 255)


def test_portrait_grid_empty_is_transparent_placeholder():
    grid = assembler_grille_portraits([], colonnes=3)
    assert grid.size == (1, 1)
    assert grid.getpixel((0, 0))[3] == 0  # fully transparent
