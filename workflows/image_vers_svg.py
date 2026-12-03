#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Raster->SVG vectorization workflow: redraw images as structured, editable
SVG code.

Runs baidu/Unlimited-SVG (DeepSeek-OCR base, 3.3B MoE / 0.5B active, MIT)
through llama-server on the RX 6950 XT (measured 373 t/s, 0.7-33 s/image,
~4-5 GB VRAM). Accepts one image or a whole directory; each image produces
a .svg plus a resvg PNG preview. Measured envelope (USER VALIDATED
2026-12-03, MEMORY_BANK §1.73): faithful stylized vectorization on
rich/contrasted images at >=1024 px long side + temp 0.1-0.3 (small inputs
are auto-upscaled); precise multi-sided polygon icons are NOT reliable
(use the craft vectorcraft app for exact geometry).
"""

import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from PIL import Image

from core.config import DEFAULT_OUTPUT_DIR
from core.usvg import SVG_PROMPT, render_preview, vectorize_images
from core.process import run_engine
from workflows.base import BaseWorkflow, WorkflowRegistry

SCRIPT_CHECK_CHARGE = Path(__file__).resolve().parent.parent / "scripts" / "check_charge_systeme.py"


def _collect_images(entry: str) -> List[Path]:
    """One image path, or every image of a directory (sorted).

    Raises when two images share the same stem (a.png + a.jpg): outputs are
    named after the stem only, so the second would silently overwrite the
    first.
    """
    path = Path(entry)
    if path.is_dir():
        images = sorted(p for p in path.iterdir() if p.suffix.lower() in
                        {".png", ".jpg", ".jpeg", ".webp", ".bmp"})
        if not images:
            raise ValueError(f"No image found in {path}")
        stems: Dict[str, Path] = {}
        for image in images:
            first = stems.get(image.stem)
            if first is not None:
                raise ValueError(
                    f"Duplicate stem '{image.stem}' in {path} "
                    f"({first.name} vs {image.name}) - outputs would collide. "
                    "Split the directory or drop one file."
                )
            stems[image.stem] = image
        return images
    if not path.exists():
        raise ValueError(f"Input not found: {path}")
    return [path]


def _normalize_side(image: Path, side_min: int, work_dir: Path) -> Path:
    """Lanczos-upscales `image` when its long side is below `side_min`.

    The measured envelope needs >=1024 px on the long side (small dark
    inputs lose the subject below that). Returns the original path when no
    upscale is needed. The PIL handle is closed deterministically (Windows
    file-lock convention, PR #45).
    """
    with Image.open(image) as source:
        long_side = max(source.size)
        if long_side >= side_min:
            return image
        factor = side_min / long_side
        target = (max(2, round(source.width * factor)), max(2, round(source.height * factor)))
        upscaled = source.convert("RGB").resize(target, Image.LANCZOS)
    dest = work_dir / f"{image.stem}_upscaled.png"
    upscaled.save(dest)
    return dest


@WorkflowRegistry.register
class ImageVersSvgWorkflow(BaseWorkflow):
    """Raster->SVG vectorization (Unlimited-SVG 3.3B MoE via llama-server)."""

    name = "image_vers_svg"
    description = (
        "Redraw raster images as structured editable SVG (Unlimited-SVG 3.3B MoE "
        "via llama-server, ~4-5 GB VRAM, 0.7-33 s/image; >=1024 px auto-upscale, "
        "validated 2026-12-03) — each image -> .svg + resvg PNG preview. "
        "Stylized vectorization; NOT for precise polygon icons (use vectorcraft)"
    )

    emoji = "📐"

    # CLI declaration (audit §2.2 keystone). --input / --output-dir come
    # from the flat table.
    PARAMETRES = [
        dict(flags=("--temp",), type=float, default=0.1,
             help="Sampling temperature (0.1-0.3 icons/diagrams, 0.5-0.8 "
                  "natural scenes per the model card)."),
        dict(flags=("--side-min",), type=int, default=1024,
             help="Minimum long side before inference; smaller images are "
                  "lanczos-upscaled first (measured envelope: >=1024 px)."),
        dict(flags=("--max-tokens",), type=int, default=16000,
             help="Generation token budget (rich SVGs measured 7-10k tokens)."),
        dict(flags=("--render-width",), type=int, default=512,
             help="resvg PNG preview width (0 = skip the preview)."),
    ]

    def run(self, params: Dict[str, Any]) -> Dict[str, Any]:
        entry = params.get("image") or params.get("input")
        if not entry:
            raise ValueError(
                "The image_vers_svg workflow requires an input image or directory "
                "(-i / --input)."
            )
        images = _collect_images(entry)
        output_dir = params.get("output_dir", DEFAULT_OUTPUT_DIR)
        os.makedirs(output_dir, exist_ok=True)
        render_width = int(params.get("render_width", 512))
        temperature = float(params.get("temp", 0.1))
        # Global --seed (flat table, -1 = random): pin it explicitly for
        # reproducible A/B per the repo contract.
        seed = int(params.get("seed", -1))
        max_tokens = int(params.get("max_tokens", 16000))
        side_min = int(params.get("side_min", 1024))

        # Load pre-check (AGENTS.md rule: never launch heavy generation on a busy machine)
        if SCRIPT_CHECK_CHARGE.exists():
            self.log("System load pre-check (CPU/GPU/RAM/VRAM)...")
            check = run_engine(
                [sys.executable, str(SCRIPT_CHECK_CHARGE)],
                capture=False, check=False, timeout=300, etiquette="load check",
            )
            if check.returncode == 1:
                raise RuntimeError(
                    "Busy machine (check_charge_systeme exit 1) - wait for a free "
                    "slot before relaunching."
                )

        self.log(
            f"Vectorizing {len(images)} image(s) (Unlimited-SVG, temp {temperature}, "
            f"seed {seed})..."
        )
        with tempfile.TemporaryDirectory(prefix="usvg_work_") as work_dir:
            normalized = [
                str(_normalize_side(image, side_min, Path(work_dir)))
                for image in images
            ]
            result = vectorize_images(
                normalized,
                prompt=SVG_PROMPT,
                temperature=temperature,
                seed=seed,
                max_tokens=max_tokens,
            )

        files: List[str] = []
        for original, item in zip(images, result["items"]):
            svg_path = Path(output_dir) / f"{original.stem}.svg"
            svg_path.write_text(item["svg"] + "\n", encoding="utf-8")
            files.append(str(svg_path))
            if render_width > 0:
                preview = Path(output_dir) / f"{original.stem}_svg_preview.png"
                render_preview(str(svg_path), str(preview), width=render_width)
                files.append(str(preview))
            tronque = " TRUNCATED (raise --max-tokens)" if item["truncated"] else ""
            self.log(
                f"{original.name}: {item['tokens']} tokens, "
                f"encode {item['encode_s']:.1f}s + generate {item['generation_s']:.1f}s"
                f"{tronque}",
                emoji="⏱️",
            )

        self.log(f"SVG saved: {files[0]}", emoji="✅")
        return {"output_file": files[0], "files": files,
                "server_log": result["server_log"]}
