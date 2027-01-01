#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Section index and bounded reader for big project docs (MEMORY_BANK...).

Ported from github.com/toyxyz/Anime-Character-AI-Guide (MIT), adapted
2027-01-01 (/pepites): the source repo ships Sections.json, a hand-maintained
index mapping agent topics to 1-based inclusive line ranges of Guide.md, so an
agent reads "the common sections, the requested topic and the final review"
instead of the whole 129 KB file. This port makes the index GENERATED instead
of hand-maintained (it can never go stale: it is rebuilt from the headings at
each call) and adds the reader command the source implies.

Sections span from their heading to the line before the next heading of the
same or higher level, so a `##` section includes its `###` subsections —
same unit as the source ("1-based inclusive lines").

Commands (run from the repo root):
  uv run python scripts/doc_sections.py list docs/MEMORY_BANK.md
  uv run python scripts/doc_sections.py show docs/MEMORY_BANK.md "1.77"
  uv run python scripts/doc_sections.py index docs/MEMORY_BANK.md --out docs/DOC_INDEX.json
"""

import argparse
import json
import re
import sys
from pathlib import Path

HEAD = re.compile(r"^(#{1,6})\s+(.*?\S)\s*$")


def sections(path: str) -> list[dict]:
    """Parse headings into sections: one dict per heading with its line range."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    heads = [{"line": i + 1, "level": len(m.group(1)), "title": m.group(2)}
             for i, line in enumerate(lines) if (m := HEAD.match(line))]
    for n, head in enumerate(heads):
        end = heads[n + 1]["line"] - 1 if n + 1 < len(heads) else len(lines)
        nxt = next((h["line"] for h in heads[n + 1:] if h["level"] <= head["level"]), len(lines) + 1)
        head["range"] = [head["line"], nxt - 1]
        head["self_end"] = end  # range minus sub-headings, if ever needed
    return heads


def _pick(heads: list[dict], needle: str) -> dict:
    """Exact title match first, then unique prefix; unambiguous or fail."""
    for head in heads:
        if head["title"] == needle:
            return head
    hits = [h for h in heads if h["title"].lower().startswith(needle.lower())]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        raise SystemExit(f"ambiguous section '{needle}': " +
                         "; ".join(f"{h['title']} (l.{h['line']})" for h in hits))
    raise SystemExit(f"no section matching '{needle}' — run 'list' to see titles")


def main() -> int:
    parser = argparse.ArgumentParser(description="List, read or index sections of a big markdown doc")
    parser.add_argument("command", choices=["list", "show", "index"])
    parser.add_argument("doc", help="markdown file (docs/MEMORY_BANK.md...)")
    parser.add_argument("section", nargs="?", help="section title (exact or unique prefix), for 'show'")
    parser.add_argument("--out", help="write the index JSON here, for 'index'")
    parser.add_argument("--level", type=int, default=None, help="'list': only headings at this depth (1-6)")
    parser.add_argument("--max", type=int, default=200, help="'list': cap the output rows (default 200)")
    args = parser.parse_args()

    if args.command == "show":
        if not args.section:
            raise SystemExit("'show' needs a section title")
        heads = sections(args.doc)
        head = _pick(heads, args.section)
        lines = Path(args.doc).read_text(encoding="utf-8").splitlines()
        start, end = head["range"]
        body = lines[start - 1:end]
        print(f"# {head['title']} — {args.doc} lines {start}-{end} ({len(body)} lines)")
        print("\n".join(body))
        return 0

    if args.command == "index":
        heads = sections(args.doc)
        payload = {
            "source": args.doc,
            "unit": "1-based inclusive lines",
            "sections": {h["title"]: h["range"] for h in heads},
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"index written: {args.out} ({len(heads)} sections)")
        else:
            print(text)
        return 0

    heads = sections(args.doc)
    if args.level:
        heads = [h for h in heads if h["level"] == args.level]
    shown = heads[:args.max]
    for head in shown:
        indent = "  " * (head["level"] - 1)
        start, end = head["range"]
        print(f"l.{start:>5}-{end:>5}  {indent}{head['title']}")
    if len(heads) > len(shown):
        print(f"... {len(heads) - len(shown)} more (--max {args.max})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:  # piped into head/less: they closed the pipe on purpose
        sys.exit(0)
