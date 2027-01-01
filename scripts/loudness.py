#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI: BS.1770-4 meter and soft-clip mastering ladder (core/loudness.py).

measure: integrated LUFS, sample peak and true peak of a stereo 48 kHz WAV.
master: soft-clip drive ladder to a target LUFS under a true-peak ceiling;
a too-sparse mix ships quieter rather than crushed and is flagged.

Examples (run from the repo root):
  uv run python scripts/loudness.py measure output/track.wav
  uv run python scripts/loudness.py master output/track.wav output/track_mastered.wav \
      --target -14 --ceiling -2
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

from core.loudness import master, measure  # noqa: E402


def _stereo(path: Path):
    data, sr = sf.read(str(path), dtype="float64", always_2d=True)
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    return data[:, 0].tolist(), data[:, 1].tolist(), sr


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    seen = commands.add_parser("measure")
    seen.add_argument("file", type=Path)
    make = commands.add_parser("master")
    make.add_argument("file", type=Path)
    make.add_argument("out", type=Path)
    make.add_argument("--target", type=float, default=-14.0, help="target LUFS (default -14)")
    make.add_argument("--ceiling", type=float, default=-2.0, help="true-peak ceiling dB (default -2)")
    args = parser.parse_args()
    try:
        left, right, sr = _stereo(args.file)
        if args.command == "measure":
            print(json.dumps(measure(left, right, sr), indent=2))
            return 0
        out_l, out_r, info = master(left, right, target_lufs=args.target,
                                    ceiling_db=args.ceiling, sr=sr)
        sf.write(str(args.out), np.stack([out_l, out_r], axis=1), sr, subtype="PCM_24")
        print(json.dumps(info, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
