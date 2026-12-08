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

        canvas.paste(resized, (offset_x, offset_y), resized)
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
