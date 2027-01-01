#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI: close-up crops and labeled moments strips (core/closeups.py).

crops: capture a fixed grid of 4x zoomed regions of one image (every junction
gets looked at). strip: tile evenly spaced frames of a sequence into one
labeled review strip, optionally stamped with t= times.

Examples (run from the repo root):
  uv run python scripts/closeups.py crops render.png --out output/demo/crops
  uv run python scripts/closeups.py strip output/demo/turntable --out strip.png --times 0 1 2
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.closeups import crop_grid, moments_strip  # noqa: E402
from core.video_verify import frame_paths  # noqa: E402


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    crops = commands.add_parser("crops")
    crops.add_argument("image", type=Path)
    crops.add_argument("--out", type=Path, required=True, help="output folder for the zoomed crops")
    crops.add_argument("--scale", type=int, default=4)
    strip = commands.add_parser("strip")
    strip.add_argument("folder", type=Path, help="folder of numbered PNG frames")
    strip.add_argument("--out", type=Path, required=True)
    strip.add_argument("--cols", type=int, default=8)
    strip.add_argument("--times", type=float, nargs="*", default=None,
                       help="seconds per frame; enables t= labels")
    strip.add_argument("--fps", type=float, default=24.0)
    args = parser.parse_args()
    try:
        if args.command == "crops":
            written = crop_grid(str(args.image), str(args.out), scale=args.scale)
            print("\n".join(written))
            return 0
        paths = frame_paths(str(args.folder))
        if args.times is not None:
            times = args.times if len(args.times) == len(paths) else [
                i / args.fps for i in range(len(paths))
            ]
        else:
            times = None
        print(moments_strip(paths, str(args.out), cols=args.cols, times=times))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
