#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic self-checks attached to a produced artifact.

Every render/generation job can append named check rows and write them as a
sibling ``report.json`` next to the artifact. Each row is ``{"check", "pass",
"detail", "values"}``: numbers, not adjectives. The blind-review brief then
treats "every check in report.json passes" as one gradable ground-truth
sentence, and a validation page can quote the numbers directly.

Ported from github.com/dannystuart/sketch-to-3d (MIT), scripts/render.mjs
(report structure and ok/FAIL printing), adapted 2026-12-31 (/pepites).
"""

import json
import os
from typing import Any, Dict, List, Optional


class Checks:
    """Ordered check rows for one artifact, saved as report.json."""

    def __init__(self, artifact: Optional[str] = None, meta: Optional[Dict[str, Any]] = None):
        self.artifact = artifact
        self.meta = dict(meta or {})
        self.rows: List[Dict[str, Any]] = []

    def add(self, check: str, ok: bool, detail: str = "", **values: Any) -> None:
        """Append one named check. Extra numeric keyword args land in "values"."""
        self.rows.append(
            {"check": check, "pass": bool(ok), "detail": str(detail),
             "values": {k: v for k, v in values.items()}}
        )

    def failed(self) -> List[str]:
        """Names of the failing checks, in order."""
        return [r["check"] for r in self.rows if not r["pass"]]

    def summary(self) -> Dict[str, Any]:
        """Whole report as a plain dict (also the on-disk shape)."""
        return {
            "artifact": self.artifact,
            "meta": self.meta,
            "passed": sum(1 for r in self.rows if r["pass"]),
            "failed": sum(1 for r in self.rows if not r["pass"]),
            "checks": self.rows,
        }

    def assert_all(self) -> None:
        """Raise ValueError naming every failing check (a gate, not a report)."""
        bad = self.failed()
        if bad:
            raise ValueError("Failed checks: " + ", ".join(bad))

    def save(self, path: str) -> None:
        """Atomic write of report.json (temp file + replace, chmod 0600)."""
        with open(path + ".tmp", "w", encoding="utf-8") as file:
            json.dump(self.summary(), file, indent=2)
            file.write("\n")
        os.replace(path + ".tmp", path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def load(path: str) -> Dict[str, Any]:
    """Read a report.json back as a plain dict."""
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def format_rows(report: Dict[str, Any]) -> List[str]:
    """One line per check, 'ok'/'FAIL' prefix, key numbers after a pass
    and full values after a failure (a pass needs no evidence)."""
    lines = []
    for row in report.get("checks", []):
        if row["pass"]:
            nums = " · ".join(f"{k} {v}" for k, v in row["values"].items())
            lines.append(f"  ok    {row['check']}" + (f" · {nums}" if nums else ""))
        else:
            lines.append(f"  FAIL  {row['check']} — {row['detail']}")
            for k, v in row["values"].items():
                lines.append(f"          {k}: {v}")
    return lines
