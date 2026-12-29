#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests of core/sprite_postprocess.py loop-seam repair helpers (GAS port).

Deterministic synthetic RGBA frames — no generation, no GPU. Same spirit as
tests/test_media_export.py.
"""

import numpy as np
from PIL import Image

from core.sprite_postprocess import (
    close_cyclic_loop_seam,
    steady_walk_floor,
    temporal_clean_rgba_frames,
)

SIZE = 64


def _blob_frame(cx: int, cy: int, *, color=(200, 60, 60, 255), radius=12, size=SIZE):
    """A filled opaque disc (the character body) on a transparent frame."""
    arr = np.zeros((size, size, 4), dtype=np.uint8)
    yy, xx = np.mgrid[:size, :size]
    mask = (xx - cx) ** 2 + (yy - cy) ** 2 <= radius**2
    arr[mask] = color
    return Image.fromarray(arr, "RGBA")


def _bottom_row_y(img: Image.Image) -> int:
    alpha = np.asarray(img.convert("RGBA"))[:, :, 3]
    ys = np.where((alpha > 24).any(axis=1))[0]
    return int(ys.max())


def test_steady_walk_floor_aligns_small_drift_to_median():
    # 128 px frames (2.5% tolerance = 3.2 px): bottoms drift by 2 px -> whole
    # pixel shifts with grid=1, all aligned on the median floor.
    frames = [
        _blob_frame(64, 100, radius=24, size=128),
        _blob_frame(64, 99, radius=24, size=128),
        _blob_frame(64, 101, radius=24, size=128),
    ]
    out, shifts = steady_walk_floor(frames, grid=128, loop=False)  # 128 cells -> step 1 px
    assert shifts and any(shifts)
    bottoms = [_bottom_row_y(im) for im in out]
    assert len(set(bottoms)) == 1


def test_steady_walk_floor_rejects_large_drift_and_bad_grid():
    base = _blob_frame(32, 30)  # large drift: 8 px spread > 2.5% of 64
    drifted = _blob_frame(32, 38)
    out, shifts = steady_walk_floor([base, drifted], grid=1, loop=False)
    assert shifts == [] and out[0] is base

    frames = [_blob_frame(32, 40), _blob_frame(32, 42)]
    out, shifts = steady_walk_floor(frames, grid=5, loop=False)  # 64 % 5 != 0
    assert shifts == []


def test_steady_walk_floor_reconciles_loop_endpoints():
    # Endpoints at the median floor, middle frame 1 px lower: loop mode must
    # reconcile the endpoint shifts to a common value instead of moving one
    # endpoint and tearing the join.
    frames = [
        _blob_frame(64, 101, radius=24, size=128),
        _blob_frame(64, 100, radius=24, size=128),
        _blob_frame(64, 99, radius=24, size=128),
    ]
    out, shifts = steady_walk_floor(frames, grid=128, loop=True)
    # Contract: equal SHIFTS on the two endpoints (never tear the join by
    # translating one endpoint alone) — even if a 1px measurement noise keeps
    # their absolute floors 1px apart.
    assert shifts[0] == shifts[-1] != 0


def test_temporal_clean_removes_shadow_puddle_below_ankle():
    body = _blob_frame(32, 30)  # body ends around y=42 -> ankle ~ y=39
    frames = [body]
    for _ in range(2):
        fr = _blob_frame(32, 30)
        arr = np.asarray(fr).copy()
        # Detached dark puddle below the ankle line, left of the body column
        arr[50:58, 8:20] = (15, 15, 18, 255)
        frames.append(Image.fromarray(arr, "RGBA"))
    cleaned = temporal_clean_rgba_frames(frames)
    puddle = np.asarray(cleaned[1])[50:58, 8:20, 3]
    assert puddle.max() == 0  # shadow gone
    body_alpha = np.asarray(cleaned[1])[28:34, 28:38, 3]
    assert body_alpha.min() == 255  # body untouched


def test_temporal_clean_short_sequence_is_noop():
    frames = [_blob_frame(32, 30), _blob_frame(32, 30)]
    out = temporal_clean_rgba_frames(frames)
    assert [np.asarray(a).tobytes() for a in out] == [np.asarray(b).tobytes() for b in frames]


def test_close_cyclic_seam_pulls_trailing_centroid_toward_frame0():
    # 8 frames; radius-24 body at cx=28; two trailing frames offset by 4 px
    # (IoU ~0.81 > the 0.78 gate): trailing centroids must move LEFT toward
    # frame 0's centroid after the blend.
    frames = [_blob_frame(28, 32, radius=24) for _ in range(6)]
    frames += [_blob_frame(32, 32, radius=24), _blob_frame(32, 32, radius=24)]
    out = close_cyclic_loop_seam(frames, blend_frames=2)

    def centroid_x(img):
        a = np.asarray(img.convert("RGBA"))[:, :, 3]
        ys, xs = np.where(a > 24)
        return float(xs.mean())

    # Step 0 blends at sub-pixel weight (centroid may round identical);
    # step 1 at w=0.48 must show a measurable pull toward frame 0.
    assert centroid_x(out[6]) <= centroid_x(frames[6])
    assert centroid_x(out[7]) < centroid_x(frames[7])
    # Earlier frames untouched.
    assert np.asarray(out[0]).tobytes() == np.asarray(frames[0]).tobytes()


def test_close_cyclic_seam_skips_unrelated_silhouette():
    frames = [_blob_frame(32, 32, color=(200, 60, 60, 255)) for _ in range(6)]
    # Trailing frame = a big DIFFERENT shape (wide bar): IoU far below 0.78.
    bar = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    arr = np.zeros((SIZE, SIZE, 4), dtype=np.uint8)
    arr[10:20, 4:60] = (30, 200, 90, 255)
    bar = Image.fromarray(arr, "RGBA")
    frames.append(bar)
    frames.append(bar)
    out = close_cyclic_loop_seam(frames, blend_frames=2)
    assert np.asarray(out[6]).tobytes() == np.asarray(bar).tobytes()
    assert np.asarray(out[7]).tobytes() == np.asarray(bar).tobytes()


def test_close_cyclic_seam_short_sequence_and_empty_noop():
    frames = [_blob_frame(32, 32) for _ in range(5)]
    assert close_cyclic_loop_seam(frames) is frames
    empty = [Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0)) for _ in range(8)]
    assert close_cyclic_loop_seam(empty) is empty  # no silhouette -> noop
