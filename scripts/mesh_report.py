#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Numeric health gate for one or more GLB files (CLI over core.mesh_report).

Parses each GLB with a stdlib-only reader and grades mesh invariants as
core.checks rows: degenerate triangles, flipped winding, non-manifold edges,
duplicated positions, islands, bbox. Saves a sibling report per file
(<glb>.mesh_report.json) and prints one ok/FAIL line per check.

Ported from github.com/toyxyz/Anime-Character-AI-Guide (MIT) check_*.cjs
pattern (numeric gates, staged matrix, exit code = verdict), adapted
2027-01-01 (/pepites). The numeric twin of scripts/render_turntable.py:
run both before putting a 3D asset on a validation page.

Examples (run from the repo root):
  uv run python scripts/mesh_report.py godot_assets/casque_3d_prop.glb
  uv run python scripts/mesh_report.py godot_assets/*.glb --out-dir output/mesh_reports
  uv run python scripts/mesh_report.py mesh.glb --dup-gate 0.02 --islands-gate 8
"""

import argparse
import glob
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.checks import format_rows  # noqa: E402
from core.mesh_report import check_file  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Grade GLB mesh invariants into a checks.py report")
    parser.add_argument("glb", nargs="+", help="GLB file(s) or glob patterns")
    parser.add_argument("--out-dir", default=None, help="write reports here instead of next to each GLB")
    parser.add_argument("--degenerate-gate", type=float, default=0.001, help="max zero-area triangle ratio (default 0.001)")
    parser.add_argument("--flipped-gate", type=int, default=0, help="max flipped-winding edges (default 0)")
    parser.add_argument("--nonmanifold-gate", type=int, default=None, help="max non-manifold edges (default: evidence only)")
    parser.add_argument("--dup-gate", type=float, default=None, help="max duplicated vertex ratio (default: evidence only)")
    parser.add_argument("--islands-gate", type=int, default=32, help="max connected components (default 32)")
    args = parser.parse_args()

    files: list[str] = []
    for pattern in args.glb:
        found = sorted(glob.glob(pattern))
        files.extend(found if found else [pattern])

    any_failed = False
    for path in files:
        try:
            out = None
            if args.out_dir:
                Path(args.out_dir).mkdir(parents=True, exist_ok=True)
                out = str(Path(args.out_dir) / (Path(path).name + ".mesh_report.json"))
            summary = check_file(
                path, out=out,
                degenerate_gate=args.degenerate_gate,
                flipped_gate=args.flipped_gate,
                nonmanifold_gate=args.nonmanifold_gate,
                dup_gate=args.dup_gate,
                islands_gate=args.islands_gate,
            )
        except Exception as exc:  # unreadable GLB is a failed check, not a crash
            print(f"FAIL {path} — unreadable: {exc}")
            any_failed = True
            continue
        failed = summary["failed"]
        print(f"{path}: {summary['passed']} ok · {failed} FAIL -> {summary['report']}")
        for line in format_rows(summary):
            print(line)
        any_failed = any_failed or failed > 0

    return 1 if any_failed else 0


if __name__ == "__main__":
    sys.exit(main())
