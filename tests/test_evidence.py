# -*- coding: utf-8 -*-
"""Provenance tagging: measured/estimated/guessed vocabulary, untagged listed."""

import pytest

from core.evidence import tag, write_evidence


def test_tag_sets_fields():
    record = {"name": "camera"}
    tag(record, "measured", "read off the GLB transform", error=0.0012)
    assert record["evidence"] == "measured" and record["basis"] == "read off the GLB transform"
    assert record["error"] == 0.0012
    tag(record, "guessed")
    assert record["evidence"] == "guessed" and record["basis"] == ""


def test_tag_rejects_bad_status():
    with pytest.raises(ValueError, match="Invalid evidence status"):
        tag({"name": "x"}, "vibes")
    with pytest.raises(ValueError, match="Invalid evidence status"):
        tag({"name": "x"}, "MEASURED")


def test_write_evidence_lists_untagged(tmp_path):
    records = [
        {"name": "zeta", "evidence": "estimated", "basis": "typical size", "error": 0.05},
        {"name": "alpha", "evidence": "measured", "basis": "solved", "error": 0.002},
        {"name": "invented"},
    ]
    path = tmp_path / "evidence.md"
    counts = write_evidence(records, str(path))
    assert counts == {"measured": 1, "estimated": 1, "guessed": 0, "UNTAGGED": 1}
    text = path.read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if line.startswith("| ")]
    # Summary line, header, separator, then rows sorted by status order then name.
    assert "1 measured, 1 estimated, 0 guessed, 1 UNTAGGED" in text
    assert lines[0].startswith("| object |")
    assert "invented | UNTAGGED |" in text
    assert "±0.2 cm" in text and "±5 cm" in text


def test_write_evidence_raw_unit(tmp_path):
    path = tmp_path / "evidence.md"
    write_evidence([{"name": "a", "evidence": "measured", "basis": "b", "error": 0.3}], str(path), unit="")
    assert "±0.3" in path.read_text(encoding="utf-8")
