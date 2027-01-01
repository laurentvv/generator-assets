#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CLI for the blind review log (core/blind_review.py).

Prepares anonymous packets, prints the neutral reviewer brief, records the
reviewer's structured JSON report and tracks user acceptance. It never renders,
sends files or spawns a reviewer — spawn one fresh independent sub-agent (ZCode
Agent tool) per round with ONLY the printed brief and the packet pictures.

Exit codes: status 0 = approved/accepted (delivery allowed), 1 = open round,
2 = invalid input or transition. Other commands exit 0 on success.

Examples (run from the repo root):
  uv run python scripts/blind_review.py prepare output/blind_review/shot.log.json \
      --frame 24 renders/near.png --frame 81 renders/wide.png --brief
  uv run python scripts/blind_review.py brief output/blind_review/shot.log.json --packet <dir>
  uv run python scripts/blind_review.py record output/blind_review/shot.log.json \
      --reviewer r01 --report output/blind_review/report-01.json --packet <dir>
  uv run python scripts/blind_review.py status output/blind_review/shot.log.json --still renders/near.png
"""

import argparse
import json
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.blind_review import (  # noqa: E402
    ask_human,
    brief,
    human_decision,
    keep,
    prepare_round,
    record,
    status,
)


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = cli.add_subparsers(dest="action", required=True)
    for action in ("prepare", "brief", "record", "keep", "ask", "human", "status", "handoff"):
        parser = commands.add_parser(action)
        parser.add_argument("log", type=Path, help="private review log JSON (under output/, git-ignored)")
        if action == "brief":
            parser.add_argument(
                "--report-format",
                action="store_true",
                help="after the verdict, ask the same reviewer to format their answer",
            )
        if action in ("brief", "record", "ask"):
            parser.add_argument("--packet", type=Path, required=True, help="anonymous folder returned by prepare")
        if action in ("prepare", "status", "keep"):
            parser.add_argument(
                "--input",
                nargs=2,
                action="append",
                default=[],
                metavar=("LABEL", "FILE"),
                help="fingerprint a stage, scene or settings file tracked with the review",
            )
        if action == "prepare":
            choices = parser.add_mutually_exclusive_group(required=True)
            choices.add_argument(
                "--frame",
                nargs=2,
                action="append",
                metavar=("NUMBER", "PNG"),
                help="two or three film frames with identical dimensions",
            )
            choices.add_argument(
                "--view",
                nargs=2,
                action="append",
                metavar=("NUMBER", "PNG"),
                help="two or three interactive views, each with its own fixed size",
            )
            choices.add_argument(
                "--still",
                action="append",
                metavar="PNG",
                help="one finished photograph",
            )
            parser.add_argument("--change", action="append", default=[], help="what changed since the previous round")
            parser.add_argument("--base-round", type=int, help="round selected with keep")
            parser.add_argument(
                "--brief",
                action="store_true",
                help="verify the anonymous copies and print the neutral reviewer question",
            )
        elif action == "keep":
            parser.add_argument("--round", type=int, required=True)
            parser.add_argument("--source", required=True, help="saved editable version or recipe")
            parser.add_argument("--protect", required=True, help="visible cue to preserve")
            parser.add_argument("--evidence", required=True, help="what makes this version stronger")
        elif action == "human":
            parser.add_argument("--round", type=int, required=True, help="reviewed round the user saw")
            parser.add_argument("--decision", choices=("accept", "revise"), required=True)
            parser.add_argument("--feedback", help="short description of the requested changes")
        elif action == "status":
            parser.add_argument("--still", action="append", metavar="PNG", help="verify the delivery image")
        elif action == "record":
            parser.add_argument("--reviewer", required=True, metavar="ALIAS", help="fresh alias, never reused")
            parser.add_argument("--report", type=Path, required=True, help="the reviewer's full JSON reply")
    args = cli.parse_args()
    log = str(args.log)
    try:
        if args.action == "prepare":
            if args.still:
                mode, candidates = "still", [(1, args.still[0])]
            elif args.view:
                mode, candidates = "views", [(int(n), p) for n, p in args.view]
            else:
                mode, candidates = "sequence", [(int(n), p) for n, p in args.frame]
            result = prepare_round(
                log,
                mode,
                candidates,
                changes=args.change,
                inputs=args.input,
                base_round=args.base_round,
                with_brief=args.brief,
            )
        elif args.action == "brief":
            result = brief(log, args.packet, args.report_format)
        elif args.action == "record":
            result = record(log, args.packet, args.reviewer, args.report)
        elif args.action == "keep":
            result = keep(log, args.round, args.source, args.protect, args.evidence, inputs=args.input)
        elif args.action == "ask":
            result = ask_human(log, args.packet)
        elif args.action == "human":
            result = human_decision(log, args.round, args.decision, feedback=args.feedback)
        elif args.action == "handoff":
            result = status(log, handoff=True, check=False)
        else:
            result = status(log, still=args.still, inputs=args.input)
        if result is not None:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        return int(args.action == "status" and result["state"] not in ("approved", "accepted"))
    except (OSError, ValueError, TypeError, KeyError, struct.error, zlib.error) as error:
        print(f"Review check failed. {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
