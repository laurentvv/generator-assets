#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Image -> PBR maps workflow: turn existing textures into six-map PBR sets.

Drives aimpowerment/ComfyUI-PBR-Material-Generator (Apache-2.0, AI-free pure
tensor math) through the real ComfyUI HTTP API on one headless server session
per batch. CPU mode by default: zero VRAM contention with the C++ engines.
Each image produces {stem}_pbr_{base_color,depth_map,normal_map,roughness_map,
metalness_map,ao_map}.png. Measured envelope (USER VALIDATED 2026-12-06,
MEMORY_BANK §1.74): clean depth/normal/AO/roughness on the smoke input, all
maps rated OK; metalness is the weak map (luminance-threshold heuristic,
default strength 0.0 = black) — tune --metalness-strength for metallic
surfaces or author metalness by hand for hero materials. Hero materials also
deserve hand-authored maps overall: this is the volume/fast local path.
"""

import sys
from pathlib import Path
from typing import Any, Dict, List

from core.config import DEFAULT_COMFYUI_DIR, DEFAULT_COMFYUI_PYTHON, DEFAULT_OUTPUT_DIR
from core.comfy_pbr import DEFAULT_NODE_PARAMS, generate_pbr_maps
from core.process import run_engine
from workflows.base import BaseWorkflow, WorkflowRegistry

SCRIPT_CHECK_CHARGE = Path(__file__).resolve().parent.parent / "scripts" / "check_charge_systeme.py"

# Node knobs exposed on the CLI (flag = param name with '-' for '_'). Types
# mirror DEFAULT_NODE_PARAMS in core/comfy_pbr.py.
_PARAM_SPECS = [
    ("delight_strength", float, 0.0, "Albedo de-lighting strength (0 = keep input shadows/highlights)."),
    ("depth_contrast", float, 1.0, "Depth map contrast (0.1-4.0)."),
    ("depth_smoothness", int, 1, "Depth smoothing kernel radius (0-15)."),
    ("invert_depth", None, None, "Invert the depth map."),
    ("normal_strength", float, 2.0, "Normal map slope strength (0-20)."),
    ("normal_blur", int, 0, "Normal macro-form blur radius (0-10)."),
    ("detail_mix", float, 0.35, "Micro-detail share mixed into the normal map (0-1)."),
    ("invert_normal_y", None, None, "Flip the normal map green channel (OpenGL vs DirectX convention)."),
    ("roughness_base", float, 0.5, "Base roughness added to the map (0-1)."),
    ("roughness_contrast", float, 1.2, "Roughness contrast (0.1-4.0)."),
    ("invert_roughness", None, None, "Derive roughness from inverted depth (default on)."),
    ("metalness_threshold", float, 0.65, "Metalness luminance threshold (0-1)."),
    ("metalness_strength", float, 0.0, "Metalness strength (default 0 = black map; the weak heuristic map)."),
    ("ao_strength", float, 1.2, "Ambient occlusion strength (0-3)."),
    ("ao_radius", int, 8, "AO cavity radius in pixels (1-25)."),
]


def _collect_images(entry: str) -> List[Path]:
    """One image path, or every image of a directory (sorted).

    Same contract as image_vers_svg: raises when two images share the same
    stem, because outputs are named after the stem only.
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


@WorkflowRegistry.register
class ImageVersPbrWorkflow(BaseWorkflow):
    """Image -> 6-map PBR set (ComfyUI-PBR-Material-Generator, headless CPU)."""

    name = "image_vers_pbr"
    description = (
        "Generate a six-map PBR set (base/depth/normal/roughness/metalness/AO) "
        "from existing textures (ComfyUI-PBR node, AI-free tensor math, headless "
        "--cpu: zero VRAM contention; validated 2026-12-06) — one server session "
        "per batch, {stem}_pbr_<map>.png outputs. Metalness = weak heuristic map; "
        "hero materials deserve hand-authored maps"
    )

    emoji = "🧱"

    # CLI declaration (audit §2.2 keystone). --input / --output-dir come from
    # the flat table. Flags carry the `--pbr-` prefix (existing convention of
    # material3d) because the flat parser table is shared across workflows —
    # bare names like --normal-strength are already taken.
    PARAMETRES = [
        dict(
            flags=("--comfy-gpu",), action="store_true",
            help="Run ComfyUI without --cpu (unnecessary: the node is pure "
                 "tensor math; kept for debugging only).",
        ),
        dict(flags=("--pbr-delight-strength",), type=float, default=0.0,
             help="Albedo de-lighting strength (0 = keep input shadows/highlights)."),
        dict(flags=("--pbr-depth-contrast",), type=float, default=1.0,
             help="Depth map contrast (0.1-4.0)."),
        dict(flags=("--pbr-depth-smoothness",), type=int, default=1,
             help="Depth smoothing kernel radius (0-15)."),
        dict(flags=("--pbr-invert-depth",), action="store_true",
             help="Invert the depth map."),
        dict(flags=("--pbr-normal-strength",), type=float, default=2.0,
             help="Normal map slope strength (0-20)."),
        dict(flags=("--pbr-normal-blur",), type=int, default=0,
             help="Normal macro-form blur radius (0-10)."),
        dict(flags=("--pbr-detail-mix",), type=float, default=0.35,
             help="Micro-detail share mixed into the normal map (0-1)."),
        dict(flags=("--pbr-invert-normal-y",), action="store_true",
             help="Flip the normal map green channel (OpenGL vs DirectX convention)."),
        dict(flags=("--pbr-roughness-base",), type=float, default=0.5,
             help="Base roughness added to the map (0-1)."),
        dict(flags=("--pbr-roughness-contrast",), type=float, default=1.2,
             help="Roughness contrast (0.1-4.0)."),
        dict(flags=("--pbr-invert-roughness",), action="store_true",
             help="Derive roughness from inverted depth. Node default is "
                  "already True and a store_true flag can only force True: "
                  "turning inversion OFF is not exposed."),
        dict(flags=("--pbr-metalness-threshold",), type=float, default=0.65,
             help="Metalness luminance threshold (0-1)."),
        dict(flags=("--pbr-metalness-strength",), type=float, default=0.0,
             help="Metalness strength (default 0 = black map; the weak heuristic map)."),
        dict(flags=("--pbr-ao-strength",), type=float, default=1.2,
             help="Ambient occlusion strength (0-3)."),
        dict(flags=("--pbr-ao-radius",), type=int, default=8,
             help="AO cavity radius in pixels (1-25)."),
    ]

    def run(self, params: Dict[str, Any]) -> Dict[str, Any]:
        entry = params.get("image") or params.get("input")
        if not entry:
            raise ValueError(
                "The image_vers_pbr workflow requires an input image or directory "
                "(-i / --input)."
            )
        images = _collect_images(entry)
        output_dir = params.get("output_dir", DEFAULT_OUTPUT_DIR)

        # Forward only explicit intent: boolean store_true flags can only
        # force True (an absent flag must NOT override the node default with
        # argparse's False — that bug flipped invert_roughness on the first
        # real-path run, caught by the pixel-compare check); scalars forward
        # only when they differ from the node default.
        node_params: Dict[str, Any] = {}
        for name, param_type, _, _ in _PARAM_SPECS:
            key = "pbr_" + name
            if key not in params:
                continue
            value = params[key]
            if param_type is None:  # boolean knob
                if value:
                    node_params[name] = True
            elif value != DEFAULT_NODE_PARAMS[name]:
                node_params[name] = value

        # Load pre-check (repo contract: never launch anything on a busy
        # machine; the check is cheap and keeps the workflow pattern uniform).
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

        use_gpu = bool(params.get("comfy_gpu", False))
        mode = "GPU" if use_gpu else "CPU"
        self.log(f"PBR generation for {len(images)} image(s) (headless ComfyUI, {mode})...")
        result = generate_pbr_maps(
            [str(image) for image in images],
            output_dir=output_dir,
            node_params=node_params,
            comfyui_dir=DEFAULT_COMFYUI_DIR,
            python_exe=DEFAULT_COMFYUI_PYTHON,
            use_gpu=use_gpu,
        )

        files: List[str] = []
        for item in result["items"]:
            files.extend(item["files"])
            self.log(
                f"{Path(item['input']).name}: 6 maps in {item['elapsed_s']:.1f}s",
                emoji="⏱️",
            )
        self.log(f"PBR maps saved: {files[0]}", emoji="✅")
        return {"output_file": files[0], "files": files,
                "server_log": result["server_log"]}
