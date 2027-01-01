#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Close-up capture discipline: zoomed junction crops and labeled moments strips.

Two review artifacts that turn "look at it" into a checklist:

  - ``crop_grid``: a fixed set of regions of one image, each captured at a
    4x zoom, so every junction/corner gets looked at, not just the whole.
  - ``moments_strip``: a tiled strip of evenly spaced frames of a sequence,
    labeled with their index/time — the contact sheet that catches pops and
    static renders (feeds core/video_verify.py).

Ported from github.com/wheresryan22/anatomy (MIT) scripts/capture.mjs (--zoom,
--zoom-scale 4, "4x close-ups of every junction", SKILL.md:71-77) and
github.com/dannystuart/sketch-to-3d (MIT) render.mjs moments strip, adapted
2026-12-31 (/pepites) to Pillow.
"""

import os
from typing import Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

Region = Tuple[str, int, int, int, int]  # (name, cx, cy, w, h) in source pixels


def quad_regions(width: int, height: int) -> List[Region]:
    """Default four-region grid: quadrant-centered crops of 45% of each axis."""
    w, h = int(width * 0.45), int(height * 0.45)
    return [
        ("topleft", int(width * 0.275), int(height * 0.275), w, h),
        ("topright", int(width * 0.725), int(height * 0.275), w, h),
        ("bottomleft", int(width * 0.275), int(height * 0.725), w, h),
        ("bottomright", int(width * 0.725), int(height * 0.725), w, h),
    ]


def crop_grid(image_path: str, out_dir: str, regions: Optional[Sequence[Region]] = None, scale: int = 4) -> List[str]:
    """Capture each named region of the image at ``scale``x zoom.

    Regions are (name, cx, cy, w, h) in source pixels, clipped to the image.
    Returns the crop paths, named ``<stem>_zoom_<name>.png``.
    """
    image = Image.open(image_path).convert("RGB")
    width, height = image.size
    if regions is None:
        regions = quad_regions(width, height)
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(image_path))[0]
    written = []
    for name, cx, cy, w, h in regions:
        left = max(0, min(width, cx - w // 2))
        top = max(0, min(height, cy - h // 2))
        right = min(width, left + w)
        bottom = min(height, top + h)
        if right - left < 4 or bottom - top < 4:
            raise ValueError(f"Region {name!r} collapses to nothing on {width}x{height}")
        crop = image.crop((left, top, right, bottom))
        crop = crop.resize(((right - left) * scale, (bottom - top) * scale), Image.LANCZOS)
        path = os.path.join(out_dir, f"{stem}_zoom_{name}.png")
        crop.save(path)
        written.append(path)
    return written


def moments_strip(
    paths: Sequence[str],
    out_path: str,
    cols: int = 8,
    tile: int = 144,
    labels: Optional[Sequence[str]] = None,
    times: Optional[Sequence[float]] = None,
    fps: float = 24.0,
) -> str:
    """Tile evenly spaced frames into one labeled review strip.

    Labels default to the frame index; ``times`` (seconds) turns them into
    t=… stamps so the strip can be cross-read against a timeline.
    """
    if not paths:
        raise ValueError("No frames supplied")
    picks = [paths[int(round(i * len(paths) / cols)) % len(paths)] for i in range(cols)]
    sheet = Image.new("RGB", (tile * cols, tile))
    draw = ImageDraw.Draw(sheet)
    for i, path in enumerate(picks):
        frame = Image.open(path).convert("RGB").resize((tile, tile), Image.LANCZOS)
        sheet.paste(frame, (i * tile, 0))
        if labels is not None:
            text = labels[int(round(i * len(paths) / cols)) % len(paths)]
        elif times is not None:
            text = f"t={times[int(round(i * len(paths) / cols)) % len(paths)]:.2f}s"
        else:
            text = str(int(round(i * len(paths) / cols)) % len(paths))
        draw.rectangle([i * tile, tile - 14, i * tile + 8 * len(text) + 6, tile], fill=(0, 0, 0))
        draw.text((i * tile + 3, tile - 12), text, fill=(255, 255, 255))
    sheet.save(out_path)
    return out_path


def closeup_report(image_path: str, regions: Sequence[Region]) -> List[Dict[str, object]]:
    """Checks rows for a close-up pass: every region must resolve (non-blank)."""
    import numpy as np

    image = Image.open(image_path).convert("RGB")
    width, height = image.size
    rows = []
    for name, cx, cy, w, h in regions:
        left = max(0, min(width, cx - w // 2))
        top = max(0, min(height, cy - h // 2))
        right = max(0, min(width, cx + w // 2))
        bottom = max(0, min(height, cy + h // 2))
        pixels = np.asarray(image.crop((left, top, right, bottom)), dtype=float)
        contrast = float(pixels.max() - pixels.min())
        rows.append({"name": name, "contrast": contrast, "blank": contrast < 8.0})
    return rows
