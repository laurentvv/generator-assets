#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render a turntable of a GLB asset through headless Blender (real path).

Imports the asset, auto-frames it, and orbits a camera 360 degrees over N
frames with film-transparent EEVEE (RGBA PNGs) — the input contract of
core/video_verify.py (motion + loop checks) and core/closeups.py (moments
strip, close-up crops). The orbit is exact, so frame 0 and frame N-1 are
identical by construction and the loop seam must verify clean.

Examples (run from the repo root):
  uv run python scripts/render_turntable.py godot_assets/casque_3d_prop.glb \
      output/test_review_kit/turntable --frames 48 --size 320
"""

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.blender_ops import trouver_blender  # noqa: E402
from core.process import run_engine  # noqa: E402

BPY_TEMPLATE = r'''
import math, sys
from pathlib import Path
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
glb_path, out_dir, frames, size, elevation_deg, samples, factor = argv[0], argv[1], int(argv[2]), int(argv[3]), float(argv[4]), int(argv[5]), float(argv[6])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb_path)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
if not meshes:
    raise SystemExit("no mesh objects in " + glb_path)
corners = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
mins = Vector((min(c[i] for c in corners) for i in range(3)))
maxs = Vector((max(c[i] for c in corners) for i in range(3)))
center = (mins + maxs) / 2
dim = max(maxs - mins)
radius = dim * factor

scene = bpy.context.scene
# Blender 5.x engine enum: "BLENDER_EEVEE" (the 4.2-era "BLENDER_EEVEE_NEXT" identifier is gone).
scene.render.engine = "BLENDER_EEVEE"
eevee = scene.eevee
try:
    eevee.taa_render_samples = samples
except AttributeError:
    pass
scene.render.resolution_x = size
scene.render.resolution_y = size
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"

sun = bpy.data.lights.new("Sun", "SUN")
sun.energy = 3.0
sun_obj = bpy.data.objects.new("Sun", sun)
sun_obj.rotation_euler = (math.radians(50), 0, math.radians(30))
scene.collection.objects.link(sun_obj)

fill = bpy.data.lights.new("Fill", "AREA")
fill.energy = size * 4
fill.size = radius
fill_obj = bpy.data.objects.new("Fill", fill)
fill_obj.location = center + Vector((radius * 0.4, -radius * 0.6, radius * 0.8))
scene.collection.objects.link(fill_obj)

target = bpy.data.objects.new("Target", None)
target.location = center
scene.collection.objects.link(target)

cam = bpy.data.cameras.new("Orbit")
cam.lens = 50
cam_obj = bpy.data.objects.new("Orbit", cam)
scene.collection.objects.link(cam_obj)
track = cam_obj.constraints.new("TRACK_TO")
track.target = target
track.track_axis = "TRACK_NEGATIVE_Z"
track.up_axis = "UP_Y"
scene.camera = cam_obj

z = center.z + radius * math.sin(math.radians(elevation_deg))
horiz = radius * math.cos(math.radians(elevation_deg))
path = Path(out_dir)
path.mkdir(parents=True, exist_ok=True)
for i in range(frames):
    angle = 2 * math.pi * i / frames
    cam_obj.location = center + Vector((horiz * math.cos(angle), horiz * math.sin(angle), z))
    bpy.context.view_layer.update()
    scene.render.filepath = str(path / f"frame_{i:03d}.png")
    bpy.ops.render.render(write_still=True)
print("RENDER_OK", frames, "frames ->", out_dir)
'''


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("glb", type=Path, help="GLB asset to turn around")
    parser.add_argument("out", type=Path, help="output folder for frame_NNN.png")
    parser.add_argument("--frames", type=int, default=48)
    parser.add_argument("--size", type=int, default=320)
    parser.add_argument("--elevation", type=float, default=20.0, help="camera elevation in degrees")
    parser.add_argument("--samples", type=int, default=32, help="EEVEE render samples")
    parser.add_argument("--radius-factor", type=float, default=2.2,
                        help="camera distance as a multiple of the bbox diagonal (smaller = tighter)")
    args = parser.parse_args()
    blender_bin = trouver_blender()
    if not blender_bin:
        parser.error("Blender not found (core.blender_ops.trouver_blender)")
    with tempfile.NamedTemporaryFile("w", suffix=".py", prefix="ga_turntable_", delete=False, encoding="utf-8") as file:
        file.write(BPY_TEMPLATE)
        script_path = file.name
    run_engine(
        [blender_bin, "-b", "--python", script_path, "--",
         str(args.glb.resolve()), str(args.out.resolve()),
         str(args.frames), str(args.size), str(args.elevation), str(args.samples),
         str(args.radius_factor)],
        timeout=900, check=True, etiquette="blender turntable",
    )
    frames = sorted(args.out.glob("frame_*.png"))
    if len(frames) != args.frames:
        parser.error(f"expected {args.frames} frames, found {len(frames)}")
    print(f"{len(frames)} frames -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
