#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Face3D depth workflow: face-locked portrait regeneration.

From a single reference portrait: mediapipe 478-pt landmarks -> depth/normal
passes (CPU, zero PyTorch) -> ControlNet++ Union SDXL ProMax conditioning on
sd-cli (Vulkan). The depth pass imposes the face pose AND the close-up
framing of the reference on the generated portrait, which fixes the
"small faces melt" / face-drift failure modes (technique validated by the
user on 2026-11-29, MEMORY_BANK 1.7z).

Typical call:
    uv run python main.py -w face_depth -i portrait_ref.png \
        -p "stern medieval knight, ..." -d output/face_depth/knight
"""

import os
from typing import Any, Dict

from core.config import (
    DEFAULT_CONTROLNET_UNION,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_SDXL_GGUF,
    slugifier_texte,
)
from core.diffusion import generer_image_vulkan
from core.face_depth import assemble_ab_sheet, generate_face_passes
from workflows.base import BaseWorkflow, WorkflowRegistry


@WorkflowRegistry.register
class FaceDepthWorkflow(BaseWorkflow):
    """Face pose + framing locked by a mediapipe depth pass (ControlNet Union depth)."""

    name = "face_depth"
    description = (
        "Face-locked portrait: mediapipe depth pass from a reference face, "
        "re-rendered in a new style via ControlNet Union depth (fixes small-face melt)"
    )

    emoji = "🎭"

    # Workflow-specific CLI (shared flags: -i/--input, -p/--prompt, -d/--output-dir, --seed).
    PARAMETRES = [
        dict(flags=("--control-pass",), dest="control_pass", default="closeup_depth",
             choices=["depth", "normal", "closeup_depth", "closeup_normal"],
             help="Which generated pass conditions the render (default: closeup_depth — full-frame face, validated recipe)."),
        dict(flags=("--render-strength",), dest="render_strength", type=float, default=0.85,
             help="ControlNet strength (default 0.85, validated recipe)."),
        dict(flags=("--render-steps",), dest="render_steps", type=int, default=25,
             help="Diffusion steps (default 25, validated recipe)."),
        dict(flags=("--face-frac",), dest="face_frac", type=float, default=0.7,
             help="Closeup pass: face height fraction of the canvas (default 0.7)."),
        dict(flags=("--passes-only",), dest="passes_only", action="store_true",
             help="Only generate the depth/normal passes (CPU), skip the GPU render."),
    ]

    def run(self, params: Dict[str, Any]) -> Dict[str, Any]:
        input_path = params.get("input")
        prompt = params.get("prompt")
        if not input_path:
            raise ValueError("The face_depth workflow requires a reference portrait '-i / --input'.")
        if not params.get("passes_only") and not prompt:
            raise ValueError("The face_depth workflow requires '-p / --prompt' (or --passes-only).")

        output_dir = params.get("output_dir") or os.path.join(DEFAULT_OUTPUT_DIR, "face_depth", "run")
        os.makedirs(output_dir, exist_ok=True)
        slug = slugifier_texte(os.path.splitext(os.path.basename(input_path))[0])
        passes_dir = os.path.join(output_dir, f"{slug}_passes")

        passes = generate_face_passes(
            input_path, passes_dir, face_frac=float(params.get("face_frac") or 0.7)
        )
        if passes is None:
            raise ValueError(
                "No face detected in the reference image (overly stylized or turned face). "
                "Try a more frontal reference portrait."
            )
        print(f"🎭 Face passes written to {passes_dir}")

        control_pass = params.get("control_pass") or "closeup_depth"
        control_image = passes.get(control_pass)
        if not control_image:
            raise ValueError(f"Pass '{control_pass}' was not generated.")
        if params.get("passes_only"):
            return {"passes": passes, "output_dir": output_dir}

        # The shared parser always transmits --seed (-1 = unset): fall back to the
        # validated recipe seed instead of passing a random seed to sd-cli.
        seed = int(params.get("seed", -1))
        seed = 42 if seed < 0 else seed
        steps = int(params.get("render_steps") or 25)
        size = 1024  # validated recipe resolution
        output_path = os.path.join(output_dir, f"{slug}_face_depth.png")
        print(f"🎭 Rendering depth-conditioned portrait ({size}x{size}, steps={steps}, seed={seed})...")
        generer_image_vulkan(
            prompt,
            sd_model=os.environ.get("SD_SDXL_GGUF_PATH", DEFAULT_SDXL_GGUF),
            control_image=control_image,
            control_net=os.environ.get("SD_CONTROLNET_UNION_PATH", DEFAULT_CONTROLNET_UNION),
            control_strength=float(params.get("render_strength") or 0.85),
            control_type="normal" if control_pass.endswith("normal") else "depth",
            width=size,
            height=size,
            steps=steps,
            cfg_scale=7.0,
            seed=seed,
            output_path=output_path,
        )
        print(f"✅ Depth-conditioned portrait saved to {output_path}")

        sheet_path = os.path.join(output_dir, f"{slug}_ab_sheet.png")
        assemble_ab_sheet(input_path, output_path, output_path=sheet_path)
        print(f"📋 A/B sheet saved to {sheet_path}")

        return {
            "passes": passes,
            "output": output_path,
            "ab_sheet": sheet_path,
            "output_dir": output_dir,
        }
