# -*- coding: utf-8 -*-
"""Masked A/B packet: randomized mapping, digest-guarded blind files, ballot
unmasking (ported from github.com/Haoming9527/realistic, MIT)."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from core.blind_ab import AXES, BRIEF, prepare_ab, report_ab
from test_blind_review import write_png

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "blind_ab.py"


def make_sets(tmp_path, same=False):
    source = tmp_path / "source"
    for i, side in enumerate(("before", "after")):
        (source / side).mkdir(parents=True)
        wide = None if same else bytes(((x * 3 + y + i * 40) % 256 for y in range(3) for x in range(18)))
        close = None if same else bytes(((x + y + i * 55) % 256 for y in range(2) for x in range(9)))
        write_png(source / side / "wide.png", width=6, height=3, raster=wide)
        write_png(source / side / "close.png", width=3, height=2, raster=close)
    return source


def test_prepare_masks_and_hashes(tmp_path):
    source = make_sets(tmp_path)
    out = tmp_path / "ab"
    blind = Path(prepare_ab(source, out, "still", ["wide"]))
    assert (blind / "brief.md").read_text(encoding="utf-8") == BRIEF.format(mode="still")
    ballot = json.loads((blind / "ballot.json").read_text(encoding="utf-8"))
    assert ballot["A"] == [None] * 6 and ballot["evidence"] == [""]
    meta = json.loads((out / "key.json").read_text(encoding="utf-8"))
    assert meta["mode"] == "still" and meta["views"] == ["wide"]
    assert set(meta["key"].values()) == {"before", "after"}
    for label, side in meta["key"].items():
        name = f"{label}-1.png"
        assert hashlib.sha256((blind / name).read_bytes()).hexdigest() == meta["hashes"][name]
        # The anonymous copy is pixel-identical to its source side.
        from core.blind_review import picture
        assert picture(source / side / "wide.png")[1] == picture(blind / name)[1]


def test_report_unmasks_and_diffs(tmp_path):
    source = make_sets(tmp_path)
    out = tmp_path / "ab"
    prepare_ab(source, out, "still", ["wide"])
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))["key"]
    ballot = {"A": [3, 3, 4, 4, 3, 4], "B": [4, 4, 4, 4, 4, 5],
              "preference": "B", "evidence": ["B keeps the contact shadow under the crate"],
              "repair": "raise the key light on A to restore the contact shadow"}
    path = out / "ballot-filled.json"
    path.write_text(json.dumps(ballot), encoding="utf-8")
    result = report_ab(out, path)
    assert result["preference"] == key["B"]  # unmasked
    assert result["delta"]["total"] == result["scores"]["after"]["total"] - result["scores"]["before"]["total"]
    assert set(result["regressions"]) == {k for k in AXES if result["delta"][k] < 0}
    saved = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert saved["ballot"] == ballot and saved["identical_views"] == []


def test_report_rejects_tampering_and_bad_ballots(tmp_path):
    source = make_sets(tmp_path)
    out = tmp_path / "ab"
    prepare_ab(source, out, "still", ["wide", "close"])
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))["key"]
    # A touched blind file is refused by digest.
    blind_file = next((out / "blind").glob("[AB]-*.png"))
    data = bytearray(blind_file.read_bytes())
    data[-1] ^= 0x01
    blind_file.write_bytes(bytes(data))
    ballot_path = out / "ballot.json"
    ballot = {"A": [3] * 6, "B": [4] * 6, "preference": "tie",
              "evidence": ["same shadow story", "same materials"], "repair": "none needed"}
    ballot_path.write_text(json.dumps(ballot), encoding="utf-8")
    name = blind_file.name
    with pytest.raises(ValueError, match="Changed anonymous file"):
        report_ab(out, ballot_path)
    # Restore the exact bytes and try invalid ballots.
    label, idx = name.split("-")
    view = {"1": "wide", "2": "close"}[idx.split(".")[0]]
    from core.blind_review import picture
    _, _, clean = picture(source / key[label] / (view + ".png"))
    blind_file.write_bytes(clean)
    bad = dict(ballot, A=[6, 0, 0, 0, 0, 0])
    (out / "bad1.json").write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="six integer scores"):
        report_ab(out, out / "bad1.json")
    bad = dict(ballot, preference="A wins")
    (out / "bad2.json").write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid preference"):
        report_ab(out, out / "bad2.json")
    bad = dict(ballot, evidence=["only one note"])
    (out / "bad3.json").write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="one comparison per view"):
        report_ab(out, out / "bad3.json")


def test_identical_sets_rejected(tmp_path):
    source = tmp_path / "source"
    for side in ("before", "after"):
        (source / side).mkdir(parents=True)
        write_png(source / side / "wide.png", width=6, height=3)
    with pytest.raises(ValueError, match="Identical sets"):
        prepare_ab(source, tmp_path / "ab", "still", ["wide"])


def test_mode_view_minimums(tmp_path):
    source = make_sets(tmp_path)
    with pytest.raises(ValueError, match="Expected 2 to 3 views"):
        prepare_ab(source, tmp_path / "ab", "film", ["wide"])
    with pytest.raises(ValueError, match="Expected 1 to 3 views"):
        prepare_ab(source, tmp_path / "ab", "still", [])


def test_cli_prepare_and_report(tmp_path):
    source = make_sets(tmp_path)
    out = tmp_path / "ab"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "prepare", str(source), str(out),
         "--mode", "still", "--views", "wide"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert (Path(result.stdout.strip()) / "brief.md").is_file()
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))["key"]
    ballot = {"A": [4] * 6, "B": [2] * 6, "preference": "A",
              "evidence": ["A resolves the rim highlight on the crate corner"],
              "repair": "soften B's normal map strength"}
    filled = out / "filled.json"
    filled.write_text(json.dumps(ballot), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "report", str(out), str(filled)],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["preference"] == key["A"]
