#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Provenance tagging for produced artifacts: say how you know.

Every parameter or object a pipeline claims gets one of exactly three
statuses — ``measured`` (solved or read off the source), ``estimated``
(placed by one view or a typical size) or ``guessed`` (not visible in the
input) — plus the basis and an optional error. The writer lists UNTAGGED
records too, so nothing invented hides.

Ported from github.com/TiElixir/blender-anything (MIT),
skills/blender-anything/scripts/blender/kit.py ``evidence``/``write_evidence``,
adapted 2026-12-31 (/pepites) from bpy objects to plain dicts so any workflow
can tag its parameters and hand the table to the blind reviewer.
"""

from typing import Any, Dict, Iterable, List, Optional

STATUSES = ("measured", "estimated", "guessed", "UNTAGGED")


def tag(record: Dict[str, Any], status: str, basis: str = "", error: Optional[float] = None) -> Dict[str, Any]:
    """Set the provenance of one record (dict). Asserts the status vocabulary."""
    if status not in ("measured", "estimated", "guessed"):
        raise ValueError(f"Invalid evidence status {status!r}")
    record["evidence"] = status
    record["basis"] = str(basis)
    if error is not None:
        record["error"] = round(float(error), 4)
    return record


def write_evidence(records: Iterable[Dict[str, Any]], path: str, unit: str = "cm") -> Dict[str, int]:
    """Markdown table of every tagged record; untagged ones are listed too.

    ``error`` is reported in ``unit`` (records carry their error in meters by
    convention, hence the ×100 default; pass ``unit=""`` to print the raw
    number). Returns the per-status counts.
    """
    rows: List[Dict[str, Any]] = []
    for record in records:
        rows.append({
            "status": record.get("evidence", "UNTAGGED"),
            "name": record.get("name", "?"),
            "basis": record.get("basis", ""),
            "error": record.get("error"),
        })
    with open(path, "w", encoding="utf-8") as file:
        file.write("# Evidence\n\n")
        file.write(", ".join(f"{sum(r['status'] == k for r in rows)} {k}" for k in STATUSES) + "\n\n")
        file.write("| object | status | how we know | error |\n|---|---|---|---|\n")
        for row in sorted(rows, key=lambda r: (STATUSES.index(r["status"]), r["name"])):
            error = ""
            if row["error"] is not None:
                value = row["error"] * 100 if unit == "cm" else row["error"]
                error = f"±{value:g} {unit}".strip()
            file.write(f"| {row['name']} | {row['status']} | {row['basis']} | {error} |\n")
    counts = {k: sum(r["status"] == k for r in rows) for k in STATUSES}
    return counts
