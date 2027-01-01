#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI for the masked A/B packet (core/blind_ab.py).

prepare: mask two candidate sets (source/{before,after}/<view>.png) into an
anonymous A/B folder with a scoring brief and a blank ballot. The reviewer
sees ONLY the printed blind folder. report: verify the anonymous files,
validate the completed ballot, unmask the preference and compute deltas.

Examples (run from the repo root):
  uv run python scripts/blind_ab.py prepare output/ab/bench01 source --mode film \
      --views wide close
  uv run python scripts/blind_ab.py report output/ab/bench01 output/ab/bench01/blind/ballot.json
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.blind_ab import prepare_ab, report_ab  # noqa: E402


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    stage = commands.add_parser("prepare")
    stage.add_argument("source", type=Path, help="folder holding before/ and after/")
    stage.add_argument("out", type=Path, help="new output folder for the blind packet")
    stage.add_argument("--mode", choices=("still", "walk", "film"), default="still")
    stage.add_argument("--views", nargs="+", required=True, help="PNG stems paired in both sets")
    final = commands.add_parser("report")
    final.add_argument("out", type=Path, help="the folder returned by prepare")
    final.add_argument("ballot", type=Path, help="completed ballot JSON")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            print(prepare_ab(args.source, args.out, args.mode, args.views))
        else:
            print(json.dumps(report_ab(args.out, args.ballot), indent=2))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
