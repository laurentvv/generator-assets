#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Numeric verification of a rendered frame sequence, inside the object mask.

Three checks, each born from a real shipped failure:

  - ``motion_report``: a video that looked animated in a contact sheet but
    whose object was byte-identical in all 122 frames. The absolute floor on
    the mean step is the key trick — a static render passes any purely
    relative threshold.
  - ``loop_report``: a wrap seam larger than a normal frame step is a visible
    hitch once per loop, and is invisible when you scrub frames by hand.
  - ``alpha_report``: "it has alpha" is not the same as "it has SOFT alpha".
    A binary cutout passes a naive check and looks like a sticker on screen.

Ported from github.com/samyost1/3dicon (MIT), skills/3dicon/iconloop/verify.py,
adapted 2026-12-31 (/pepites): frames come from a list of image paths (not a
directory glob), the mask falls back to the whole frame when the render has
no alpha, and results plug into core/checks.py rows.
"""

import os
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image


def load_frames(paths: Sequence[str]) -> np.ndarray:
    """Stack images as float RGBA (T, H, W, 4). Missing alpha is filled 255."""
    frames = []
    for path in paths:
        image = Image.open(path).convert("RGBA")
        frames.append(np.asarray(image, dtype=float))
    if not frames:
        raise ValueError("No frames supplied")
    return np.stack(frames)


def _mask(stack: np.ndarray) -> np.ndarray:
    """Object mask: alpha above 20 on any frame; whole frame when opaque."""
    if stack[..., 3].max() > 20:
        return stack[..., 3].max(axis=0) > 20
    return np.ones(stack.shape[1:3], dtype=bool)


def _steps(stack: np.ndarray, mask: np.ndarray) -> np.ndarray:
    return np.array([
        np.abs(stack[i][..., :3][mask] - stack[i - 1][..., :3][mask]).mean()
        for i in range(1, len(stack))
    ])


def motion_report(stack: np.ndarray, min_moving_fraction: float = 0.4, min_mean_step: float = 1.0) -> Dict[str, object]:
    """Did the render actually animate anything? Measured inside the object only."""
    mask = _mask(stack)
    steps = _steps(stack, mask)
    if not len(steps):
        return {"frames": len(stack), "mean_step": 0.0, "moving_frames": 0, "total_steps": 0,
                "ok": False, "note": "A single frame cannot be verified for motion."}
    moving = int((steps > steps.mean() * 0.2).sum())
    ok = moving / len(steps) >= min_moving_fraction and steps.mean() >= min_mean_step
    note = ""
    if not ok:
        note = ("The render is largely static — re-generate rather than encoding it. "
                "If mean_step is near zero the model returned the input image: check the "
                "prompt does not ask the object to hold its shape.")
    return {
        "frames": len(stack), "mean_step": float(steps.mean()), "max_step": float(steps.max()),
        "min_step": float(steps.min()), "moving_frames": moving, "total_steps": len(steps),
        "ok": bool(ok), "note": note,
    }


def loop_report(stack: np.ndarray) -> Dict[str, object]:
    """Compare the wrap-around seam against a typical frame step."""
    mask = _mask(stack)
    steps = _steps(stack, mask)
    if not len(steps):
        return {"seam": 0.0, "mean_step": 0.0, "ok": False, "note": "A single frame has no loop."}
    seam = float(np.abs(stack[0][..., :3][mask] - stack[-1][..., :3][mask]).mean())
    ok = seam <= steps.mean() * 1.5
    return {
        "seam": seam, "mean_step": float(steps.mean()), "ok": bool(ok),
        "note": "" if ok else "The loop jumps at the wrap. Was the last frame set to the first?",
    }


def alpha_report(path: str, min_partial: int = 200) -> Dict[str, object]:
    """Soft-alpha check straight off the pixels (plus ANMF/ALPH chunks for WebP).

    A binary cutout (every pixel fully opaque or fully transparent) reads as a
    sticker on screen; soft edges are what a composited sprite needs.
    """
    with open(path, "rb") as file:
        data = file.read()
    animated = alpha_chunks = 0
    if data[:4] == b"RIFF":
        animated, alpha_chunks = data.count(b"ANMF"), data.count(b"ALPH")
    image = Image.open(path)
    frames = getattr(image, "n_frames", 1)
    image.seek(frames // 2)
    alpha = np.asarray(image.convert("RGBA"), dtype=float)[..., 3]
    partial = int(((alpha > 4) & (alpha < 251)).sum())
    ok = partial > min_partial and (not animated or alpha_chunks == animated)
    return {
        "bytes": len(data), "frames": animated or frames, "alpha_chunks": alpha_chunks,
        "partial_alpha_px": partial, "ok": bool(ok),
        "note": "" if ok else "Expected soft alpha edges; a binary cutout reads as a sticker.",
    }


def contact_sheet(
    paths: Sequence[str],
    out_path: str,
    cols: int = 5,
    tile: int = 144,
    light: Tuple[int, int, int] = (251, 250, 244),
    dark: Tuple[int, int, int] = (38, 48, 31),
    label: Optional[Callable[[int, str], str]] = None,
) -> str:
    """Tile evenly spaced frames; opaque frames get one row, alpha frames get
    a light AND a dark row (each ground hides a different failure)."""
    picks = [paths[int(round(i * len(paths) / cols)) % len(paths)] for i in range(cols)]
    images = [Image.open(p).convert("RGBA") for p in picks]
    has_alpha = any(np.asarray(im)[..., 3].min() < 250 for im in images)
    rows = ((light, dark) if has_alpha else (light,))
    sheet = Image.new("RGB", (tile * cols, tile * len(rows)))
    for row_index, ground in enumerate(rows):
        for i, frame in enumerate(images):
            canvas = Image.new("RGBA", frame.size, ground + (255,))
            canvas.alpha_composite(frame)
            tile_image = canvas.convert("RGB").resize((tile, tile), Image.LANCZOS)
            sheet.paste(tile_image, (i * tile, row_index * tile))
    sheet.save(out_path)
    return out_path


def verify_frames(paths: Sequence[str]) -> Dict[str, Dict[str, object]]:
    """Full numeric pass over a frame sequence: motion + loop reports."""
    stack = load_frames(paths)
    return {"motion": motion_report(stack), "loop": loop_report(stack)}


def report_ok(report: Dict[str, Dict[str, object]]) -> bool:
    return all(part.get("ok") for part in report.values())


def print_report(report: Dict[str, Dict[str, object]]) -> None:
    """One line per check; full numbers only when a check fails
    (a pass needs no evidence — only a failure does)."""
    for name, part in report.items():
        if part.get("ok"):
            print(f"  ok    {name}")
            continue
        print(f"  FAIL  {name}")
        for key, value in part.items():
            if key in ("ok", "note"):
                continue
            print(f"          {key}: {value:.3f}" if isinstance(value, float) else f"          {key}: {value}")
        if part.get("note"):
            print(f"          {part['note']}")


def frame_paths(folder: str) -> List[str]:
    """Sorted PNG paths of a frame folder (the usual input)."""
    return sorted(os.path.join(folder, name) for name in os.listdir(folder) if name.lower().endswith(".png"))
