#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CPU-only post-processing and QA helpers for Godot 4 sprite sheets.

Provides:
- Constant-scale bounding-box registration across frames (eliminates scale jitter
  and keeps feet aligned on a shared ground line).
- Non-destructive RGBA halo/matte decontamination on semi-transparent fringe pixels
  while preserving opaque props/sparks.
- Automated sprite-sheet QA metrics (foot-slide horizontal/vertical drift,
  scale variance, empty-frame detection).
"""

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image
from scipy import ndimage


def _alpha_bbox(img: Image.Image, alpha_threshold: int = 16) -> Optional[Tuple[int, int, int, int]]:
    """Return (left, top, right, bottom) of pixels with alpha >= alpha_threshold, or None if empty."""
    rgba = img.convert("RGBA")
    alpha = np.asarray(rgba, dtype=np.uint8)[:, :, 3]
    ys, xs = np.where(alpha >= alpha_threshold)
    if xs.size == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def register_frames_constant_scale(
    frames: List[Image.Image],
    cell_size: int,
    margin_ratio: float = 0.06,
    anchor: str = "bottom",
    alpha_threshold: int = 16,
) -> List[Image.Image]:
    """
    Register a sequence of RGBA frames into uniform `cell_size x cell_size` cells
    using a single constant scale factor derived from the largest bounding box
    across all frames.

    Args:
        frames: List of PIL images (converted to RGBA).
        cell_size: Target square cell size in pixels.
        margin_ratio: Padding ratio on each side (default 0.06 = 6%).
        anchor: Vertical placement ("bottom" for grounded characters, "center" for airborne/props).
        alpha_threshold: Minimum alpha considered foreground.

    Returns:
        List of registered RGBA images of size (cell_size, cell_size).
    """
    if not frames:
        return []
    if cell_size <= 0:
        raise ValueError(f"cell_size must be > 0, got {cell_size}")
    if anchor not in ("bottom", "center"):
        raise ValueError(f"anchor must be 'bottom' or 'center', got {anchor!r}")

    rgba_frames = [f.convert("RGBA") for f in frames]
    bboxes = [_alpha_bbox(f, alpha_threshold=alpha_threshold) for f in rgba_frames]

    valid_sizes = [(b[2] - b[0], b[3] - b[1]) for b in bboxes if b is not None]
    if not valid_sizes:
        return [Image.new("RGBA", (cell_size, cell_size), (0, 0, 0, 0)) for _ in rgba_frames]

    max_w = max(w for w, _ in valid_sizes)
    max_h = max(h for _, h in valid_sizes)
    margin_px = max(1, int(round(cell_size * margin_ratio)))
    avail = max(1, cell_size - 2 * margin_px)
    scale = min(avail / max_w, avail / max_h)

    registered: List[Image.Image] = []
    for frame, bbox in zip(rgba_frames, bboxes):
        canvas = Image.new("RGBA", (cell_size, cell_size), (0, 0, 0, 0))
        if bbox is None:
            registered.append(canvas)
            continue

        cropped = frame.crop(bbox)
        new_w = max(1, int(round(cropped.width * scale)))
        new_h = max(1, int(round(cropped.height * scale)))
        resized = cropped.resize((new_w, new_h), Image.Resampling.LANCZOS)

        offset_x = (cell_size - new_w) // 2
        if anchor == "bottom":
            offset_y = cell_size - margin_px - new_h
        else:
            offset_y = (cell_size - new_h) // 2

        canvas.paste(resized, (offset_x, offset_y))
        registered.append(canvas)

    return registered


def clean_rgba_halo(
    img: Image.Image,
    alpha_threshold: int = 16,
    halo_strength: float = 0.85,
) -> Image.Image:
    """
    Decontaminate semi-transparent fringe pixels (background matte/halo bleed)
    without eroding opaque interior pixels or bright opaque sparks/props.

    - Pixels with alpha < alpha_threshold have RGB and alpha zeroed.
    - Pixels with alpha_threshold <= alpha < 255 have their RGB blended toward
      the mean RGB of their opaque (alpha == 255) 3x3 neighbors.
    """
    arr = np.array(img.convert("RGBA"), dtype=np.float32)
    alpha = arr[:, :, 3]

    # Zero out near-transparent dust/matte
    dust_mask = alpha < float(alpha_threshold)
    arr[dust_mask] = 0.0

    # Identify semi-transparent edge pixels
    fringe_mask = (alpha >= float(alpha_threshold)) & (alpha < 255.0)
    if not np.any(fringe_mask):
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")

    opaque = (alpha >= 255.0).astype(np.float32)
    h, w = alpha.shape
    padded_rgb = np.pad(arr[:, :, :3] * opaque[:, :, None], ((1, 1), (1, 1), (0, 0)), mode="edge")
    padded_w = np.pad(opaque, ((1, 1), (1, 1)), mode="edge")

    neighbor_rgb_sum = np.zeros((h, w, 3), dtype=np.float32)
    neighbor_count = np.zeros((h, w), dtype=np.float32)
    for dy in range(3):
        for dx in range(3):
            if dy == 1 and dx == 1:
                continue
            neighbor_rgb_sum += padded_rgb[dy : dy + h, dx : dx + w]
            neighbor_count += padded_w[dy : dy + h, dx : dx + w]

    has_opaque_neighbor = fringe_mask & (neighbor_count > 0.0)
    if np.any(has_opaque_neighbor):
        mean_neighbor_rgb = np.zeros_like(arr[:, :, :3])
        mean_neighbor_rgb[has_opaque_neighbor] = (
            neighbor_rgb_sum[has_opaque_neighbor] / neighbor_count[has_opaque_neighbor, None]
        )
        strength = float(np.clip(halo_strength, 0.0, 1.0))
        arr[has_opaque_neighbor, :3] = (
            (1.0 - strength) * arr[has_opaque_neighbor, :3]
            + strength * mean_neighbor_rgb[has_opaque_neighbor]
        )

    return Image.fromarray(np.clip(np.round(arr), 0, 255).astype(np.uint8), mode="RGBA")


def compute_spritesheet_qa(
    frames: List[Image.Image],
    alpha_threshold: int = 16,
    max_drift_warn_px: float = 8.0,
    max_scale_variance_warn: float = 1.20,
) -> Dict[str, Any]:
    """
    Compute Godot 4 sprite-sheet QA metrics across a sequence of frames.

    Returns a JSON-serializable dict with drift, scale variance, empty frames,
    and human-readable warnings.
    """
    empty_frames: List[int] = []
    centers_x: List[float] = []
    bottoms_y: List[int] = []
    heights: List[int] = []

    for idx, frame in enumerate(frames):
        bbox = _alpha_bbox(frame, alpha_threshold=alpha_threshold)
        if bbox is None:
            empty_frames.append(idx)
            continue
        left, top, right, bottom = bbox
        centers_x.append((left + right) / 2.0)
        bottoms_y.append(bottom)
        heights.append(bottom - top)

    max_cx_drift = 0.0
    if len(centers_x) >= 2:
        max_cx_drift = max(abs(centers_x[i] - centers_x[i - 1]) for i in range(1, len(centers_x)))

    max_by_drift = 0.0
    if len(bottoms_y) >= 2:
        max_by_drift = float(max(abs(bottoms_y[i] - bottoms_y[i - 1]) for i in range(1, len(bottoms_y))))

    scale_variance = 1.0
    if len(heights) >= 2 and min(heights) > 0:
        scale_variance = max(heights) / float(min(heights))

    warnings: List[str] = []
    if empty_frames:
        warnings.append(f"Empty frames detected at indices: {empty_frames}")
    if max_cx_drift > max_drift_warn_px:
        warnings.append(f"Horizontal foot-slide drift {max_cx_drift:.1f}px exceeds {max_drift_warn_px:.1f}px")
    if max_by_drift > max_drift_warn_px:
        warnings.append(f"Vertical ground-line drift {max_by_drift:.1f}px exceeds {max_drift_warn_px:.1f}px")
    if scale_variance > max_scale_variance_warn:
        warnings.append(f"Scale variance ratio {scale_variance:.2f} exceeds {max_scale_variance_warn:.2f}")

    return {
        "frame_count": len(frames),
        "empty_frames": empty_frames,
        "max_center_x_drift_px": round(max_cx_drift, 2),
        "max_bottom_y_drift_px": round(max_by_drift, 2),
        "scale_variance_ratio": round(scale_variance, 3),
        "warnings": warnings,
        "ok": len(warnings) == 0,
    }
# ---------------------------------------------------------------------------
# Loop-seam repair (ported from Spiffy Asset Studio / GameAssetStudio v1.3.2,
# studio_runtime/pack_spritesheet.py, MIT license — (c) 2026 JaySpiffy).
# Additive helpers for RGBA sprite loops extracted from video: the last-to-first
# frame jump, cast-shadow puddles and ground drift are the three defects the
# existing cross-dissolve loop engine (core/loop_ops.py) does not address.
# Status: TESTED (synthetic frames), NOT yet user-validated on real game loops.
# ---------------------------------------------------------------------------


def temporal_clean_rgba_frames(
    rgba_frames: List[Image.Image], *, shadows_only: bool = False
) -> List[Image.Image]:
    """Strip dark cast-shadow puddles under the ankle baseline and temporally
    stabilize fringe alpha (median of frame neighbors).

    Needs >= 3 frames; the first frame defines the body silhouette (alpha > 24)
    and the ankle line (bottom 8% of its bounding height). In later frames,
    connected dark low-luma regions below that line are zeroed when they touch
    neither the dilated frame-0 silhouette nor the dilated upper body of their
    own frame (so detached props/sparks survive).
    """
    if len(rgba_frames) < 3:
        return rgba_frames
    arrs = [np.asarray(im.convert("RGBA"), dtype=np.uint8).copy() for im in rgba_frames]
    fg0 = arrs[0][:, :, 3] > 24
    ys0 = np.where(fg0)[0]
    if ys0.size >= 16:
        f0_y0, f0_y1 = int(ys0.min()), int(ys0.max())
        f0_h = max(1, f0_y1 - f0_y0 + 1)
        y_ank = f0_y1 - max(4, int(round(0.08 * f0_h)))
        h = arrs[0].shape[0]
        yy = np.arange(h, dtype=np.int32)[:, None]
        fg0_dilated = ndimage.binary_dilation(fg0, iterations=2)
        struct3 = np.ones((3, 3), dtype=bool)
        for i in range(1, len(arrs)):
            a_i = arrs[i][:, :, 3]
            fg_i = a_i > 24
            rgb_i = arrs[i][:, :, :3].astype(np.float32)
            luma_i = 0.299 * rgb_i[:, :, 0] + 0.587 * rgb_i[:, :, 1] + 0.114 * rgb_i[:, :, 2]
            dark_low = (yy >= y_ank) & (a_i > 0) & (~fg0) & (luma_i < 32.0) & (arrs[i][:, :, :3].max(axis=2) < 38)
            if dark_low.any():
                upper_fg_i = (yy < y_ank) & fg_i
                fg_body_i = fg_i & (~dark_low)
                body_dil = ndimage.binary_dilation(fg_body_i, iterations=2)
                fg_conn, _ = ndimage.label(fg_i, structure=struct3)
                upper_labels = set(np.unique(fg_conn[upper_fg_i]).tolist()) - {0}
                labeled, n_comp = ndimage.label(dark_low, structure=struct3)
                for cid in range(1, n_comp + 1):
                    comp = labeled == cid
                    if (comp & fg0_dilated).any() or (comp & body_dil).any():
                        continue
                    comp_fg_labels = set(np.unique(fg_conn[comp]).tolist()) - {0}
                    if comp_fg_labels & upper_labels:
                        continue
                    arrs[i][comp] = 0

    if shadows_only:
        return [Image.fromarray(a, "RGBA") for a in arrs]
    alphas = np.stack([a[:, :, 3] for a in arrs], axis=0)
    out_ims: List[Image.Image] = []
    n = len(arrs)
    for i in range(n):
        prev_a = alphas[max(0, i - 1)]
        cur_a = alphas[i]
        next_a = alphas[min(n - 1, i + 1)]
        fringe = (cur_a > 12) & (cur_a < 230) & ((prev_a > 8) | (next_a > 8))
        if fringe.any():
            med_a = np.median(np.stack([prev_a, cur_a, next_a], axis=0), axis=0).astype(np.uint8)
            cur_a = cur_a.copy()
            cur_a[fringe] = med_a[fringe]
            arrs[i][:, :, 3] = cur_a
            arrs[i][cur_a == 0, :3] = 0
        out_ims.append(Image.fromarray(arrs[i], "RGBA"))
    return out_ims


def close_cyclic_loop_seam(
    cell_frames: List[Image.Image],
    blend_frames: int = 2,
    *,
    pixel_art_grid: int = 0,
) -> List[Image.Image]:
    """Smoothly align/blend the trailing frames toward frame 0 so the loop join
    stops jumping - without pixel-art blur or limb ghosts.

    Per trailing frame: measure the silhouette centroid offset vs frame 0,
    shift it partway back (ramped weight 0.20->0.48), then premultiplied-alpha
    cross-fade ONLY where both silhouettes agree (IoU >= 0.78 measured at
    aligned centroids - walk poses pass, unrelated poses are left untouched).
    With pixel_art_grid > 0 no resampling happens at all: the centroid
    correction snaps to whole pixels of the given grid size.
    """
    n = len(cell_frames)
    if n < 6:
        return cell_frames
    k = max(2, min(int(blend_frames), n // 4))
    arr0 = np.asarray(cell_frames[0].convert("RGBA"), dtype=np.float32)
    fg0 = arr0[:, :, 3] > 24.0
    if not fg0.any():
        return cell_frames
    ys0, xs0 = np.where(fg0)
    cy0, cx0 = float(ys0.mean()), float(xs0.mean())

    a0 = arr0[:, :, 3:4] / 255.0
    pm0 = arr0[:, :, :3] * a0

    out = list(cell_frames)
    start_tail = n - k
    step_px = max(1, int(round(arr0.shape[0] / float(max(1, pixel_art_grid))))) if pixel_art_grid > 0 else 1

    for step_i in range(k):
        idx = start_tail + step_i
        w = 0.20 + 0.28 * (float(step_i) / float(max(1, k - 1)))
        arr_t = np.asarray(cell_frames[idx].convert("RGBA"), dtype=np.float32)
        fgt = arr_t[:, :, 3] > 24.0
        dy, dx = 0.0, 0.0
        if fgt.any():
            yst, xst = np.where(fgt)
            dy = float(yst.mean()) - cy0
            dx = float(xst.mean()) - cx0

        if pixel_art_grid > 0:
            # Nearest integer pixel-grid centroid snap only - zero bilinear resampling or alpha cross-fade
            sy_grid = int(round((w * (-dy)) / float(step_px))) * step_px
            sx_grid = int(round((w * (-dx)) / float(step_px))) * step_px
            if sy_grid != 0 or sx_grid != 0:
                arr_u8 = np.asarray(cell_frames[idx].convert("RGBA"), dtype=np.uint8)
                shifted = np.stack(
                    [ndimage.shift(arr_u8[:, :, c], (sy_grid, sx_grid), order=0, mode="constant", cval=0) for c in range(4)],
                    axis=-1,
                ).astype(np.uint8)
                shifted[shifted[:, :, 3] == 0, :3] = 0
                out[idx] = Image.fromarray(shifted, "RGBA")
            continue

        shift_y = (1.0 - w) * dy
        shift_x = (1.0 - w) * dx
        pm0_w = np.stack(
            [ndimage.shift(pm0[:, :, c], (shift_y, shift_x), order=1, mode="constant", cval=0.0) for c in range(3)], axis=-1
        )
        a0_w = ndimage.shift(a0[:, :, 0], (shift_y, shift_x), order=1, mode="constant", cval=0.0)[:, :, None]

        # Measure shape agreement at aligned centroids so walk shifts don't fail the ghosting gate
        a0_cent = ndimage.shift(a0[:, :, 0], (dy, dx), order=1, mode="constant", cval=0.0)
        fg0_cent = a0_cent > 0.12
        inter = int(np.logical_and(fgt, fg0_cent).sum())
        union = int(np.logical_or(fgt, fg0_cent).sum())
        iou = float(inter) / float(max(1, union))
        if iou < 0.78:
            continue

        at = arr_t[:, :, 3:4] / 255.0
        pmt = arr_t[:, :, :3] * at
        shared_fg = (at > 0.12) & (a0_w[:, :, 0] > 0.12)[:, :, None]
        w_map = np.where(shared_fg, w, w * 0.25).astype(np.float32)
        pm_mix = (1.0 - w_map) * pmt + w_map * pm0_w
        a_mix = np.clip((1.0 - w_map) * at + w_map * a0_w, 0.0, 1.0)

        rgb_out = np.zeros_like(arr_t[:, :, :3])
        nz = a_mix[:, :, 0] > 1e-4
        rgb_out[nz] = np.clip(pm_mix[nz] / a_mix[nz], 0.0, 255.0)
        res = np.zeros_like(arr_t, dtype=np.uint8)
        res[:, :, :3] = np.clip(np.rint(rgb_out), 0, 255).astype(np.uint8)
        res[:, :, 3] = np.clip(np.rint(a_mix[:, :, 0] * 255.0), 0, 255).astype(np.uint8)
        res[res[:, :, 3] == 0, :3] = 0
        out[idx] = Image.fromarray(res, "RGBA")
    return out


def steady_walk_floor(
    cells: List[Image.Image], grid: int, loop: bool
) -> Tuple[List[Image.Image], List[int]]:
    """Remove small ground-plane errors by whole pixels only; never wraps a cell.

    Returns (cells, applied_shifts). Cells are returned untouched (empty
    shifts) when: the frame size is not a multiple of `grid`, any frame has an
    empty alpha bbox, the floor spread exceeds 2.5% of the frame (intentional
    lifts/gaps/perspective), or any required shift is not a whole `grid` step.
    Loop mode reconciles the two endpoint shifts so translating one endpoint
    alone cannot move the whole torso at the join.
    """
    size = cells[0].height
    if grid and size % grid:
        return cells, []
    step = size // grid if grid else 1
    boxes = []
    for cell in cells:
        box = cell.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
        if not box:
            return cells, []
        boxes.append(box)
    floor = [b[3] for b in boxes]
    # Large changes may be intentional lifts, gaps in the matte or perspective.
    if max(floor) - min(floor) > size * 0.025:
        return cells, []
    target = sorted(floor)[len(floor) // 2]
    shifts = [target - y for y in floor]
    if not any(shifts) or any(d % step for d in shifts):
        return cells, []
    if loop and shifts[0] != shifts[-1]:
        # Matching poses can differ by one faint pixel at the hoof. Translating
        # one endpoint alone would move the entire torso at the loop join.
        common = min((shifts[0], shifts[-1]), key=abs)
        shifts[0] = shifts[-1] = common
        if not any(shifts):
            return cells, []
    result = []
    for cell, dy in zip(cells, shifts):
        if not dy:
            result.append(cell)
            continue
        top, bottom = cell.getbbox()[1::2]
        if top + dy < 0 or bottom + dy > size:
            return cells, []
        moved = Image.new("RGBA", cell.size)
        moved.paste(cell, (0, dy))
        result.append(moved)
    return result, shifts
