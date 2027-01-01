#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI: numeric verification of a rendered frame sequence (core/video_verify.py).

verify: motion + loop reports over a frame folder (or explicit files), printed
one line per check, full numbers only on failure. alpha: soft-alpha check of
one sprite/WebP/PNG. sheet: light+dark contact sheet of a frame folder.
Exit 0 when every check passes, 1 otherwise, 2 on invalid input.

Examples (run from the repo root):
  uv run python scripts/video_verify.py verify output/test_review_kit/turntable
  uv run python scripts/video_verify.py alpha output/test_review_kit/icon.webp
  uv run python scripts/video_verify.py sheet output/test_review_kit/turntable --out sheet.png
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.video_verify import (  # noqa: E402
    alpha_report, contact_sheet, frame_paths, print_report, report_ok, verify_frames,
)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("folder", type=Path, help="folder of numbered PNG frames")
    alpha = commands.add_parser("alpha")
    alpha.add_argument("file", type=Path, help="sprite/WebP/PNG to check for soft alpha")
    sheet = commands.add_parser("sheet")
    sheet.add_argument("folder", type=Path, help="folder of numbered PNG frames")
    sheet.add_argument("--out", type=Path, default=None, help="output PNG (default: <folder>_sheet.png)")
    sheet.add_argument("--cols", type=int, default=5)
    args = parser.parse_args()
    try:
        if args.command == "verify":
            report = verify_frames(frame_paths(str(args.folder)))
            print_report(report)
            print(json.dumps(report, indent=2))
            return 0 if report_ok(report) else 1
        if args.command == "alpha":
            report = alpha_report(str(args.file))
            print(json.dumps(report, indent=2))
            return 0 if report["ok"] else 1
        out = args.out or args.folder.with_name(args.folder.name + "_sheet.png")
        contact_sheet(frame_paths(str(args.folder)), str(out), cols=args.cols)
        print(out)
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
