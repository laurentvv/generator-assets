# -*- coding: utf-8 -*-
"""Blind review log: canonical PNG hashing, packet tamper checks and the
round state machine (ported from github.com/Haoming9527/realistic, MIT)."""

import json
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

from core import blind_review as br

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "blind_review.py"


# ---------------------------------------------------------------------------
# Synthetic PNG builders (stdlib only, matching the module's parser)
# ---------------------------------------------------------------------------

def _chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))


def write_png(path, width=4, height=3, depth=8, color=2, extra_chunks=(),
              interlace=0, raster=None, ihdr_dims=None):
    """Write a minimal PNG. raster: raw pixels without the per-row filter bytes."""
    sample = depth // 8
    stride = (4 if color == 6 else 3) * sample
    if raster is None:
        row = bytes(range(stride))
        raster = b"".join(bytes((row[i % stride] + y * 7) % 256 for i in range(width * stride))
                          for y in range(height))
    rows = b"".join(b"\x00" + raster[y * width * stride:(y + 1) * width * stride]
                    for y in range(height))
    dims = ihdr_dims or (width, height)
    header = struct.pack(">IIBBBBB", dims[0], dims[1], depth, color, 0, 0, interlace)
    data = br.PNG + _chunk(b"IHDR", header)
    for tag, body in extra_chunks:
        data += _chunk(tag, body)
    data += _chunk(b"IDAT", zlib.compress(rows)) + _chunk(b"IEND", b"")
    Path(path).write_bytes(data)
    return Path(path)


def pass_report(frames, confidence=92):
    pics = {}
    for i, label in enumerate(frames):
        pics[label] = {
            "first": f"image {label}: a quiet interior with a table and a lit window",
            "frame": ["photographic", f"image {label}: shadow spread matches the window light"],
            "subject": ["photographic", f"image {label}: table edge shows a worn bevel catching light"],
            "elsewhere": ["photographic", f"image {label}: floor plank seams continue under the door"],
            "verdict": "pass",
        }
    return {
        "pictures": pics,
        "reason": "contact, light and materials read consistently across the set",
        "preserve": "the window light spreading across the floor",
        "reconsider": "a visible seam at the wall junction would change the verdict",
        "confidence": confidence,
        "overall": "pass",
        "findings": [],
    }


def fail_report(frames, failed_labels=None, continuity=None):
    failed_labels = failed_labels or ["A"]
    pics = {}
    for label in frames:
        verdict = "fail" if label in failed_labels else "pass"
        judgment = "rendered" if verdict == "fail" else "photographic"
        pics[label] = {
            "first": f"image {label}: a crate on a floor near a lit window",
            "frame": [judgment, f"image {label}: the crate shadow disagrees with the window direction"],
            "subject": ["photographic", f"image {label}: crate planks show a worn edge at the corner"],
            "elsewhere": ["photographic", f"image {label}: floor grain continues under the crate"],
            "verdict": verdict,
        }
    findings = [
        {
            "picture": label,
            "issue": f"image {label}: shadow cast opposite to the window light",
            "explanation": "a light on the wrong side of the crate would produce this",
            "suggested_repair": "move the key light to the window side of the crate",
            "verification": "the crate shadow falls toward the camera instead of away",
        }
        for label in failed_labels
    ]
    report = {
        "pictures": pics,
        "reason": "one surface disagrees with the lighting story",
        "preserve": "the worn crate edge at the corner",
        "reconsider": "if the shadow direction were plausible the verdict would pass",
        "confidence": 88,
        "overall": "fail",
        "findings": findings,
    }
    if len(frames) > 1:
        report["continuity"] = continuity or ["consistent", "the crate wear stays on the same corner across views"]
    return report


def write_report(tmp_path, name, report):
    path = tmp_path / name
    path.write_text(json.dumps(report), encoding="utf-8")
    return str(path)


def run_cli(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True
    )


# ---------------------------------------------------------------------------
# PNG canonicalization
# ---------------------------------------------------------------------------

def test_picture_strips_metadata_and_hashes_pixels(tmp_path):
    a = write_png(tmp_path / "a.png")
    b = write_png(tmp_path / "b.png", extra_chunks=[
        (b"tEXt", b"Comment\x00rendered by blender"), (b"eXIf", b"\x00\x01"),
    ])
    size_a, digest_a, clean_a = br.picture(a)
    size_b, digest_b, clean_b = br.picture(b)
    assert size_a == size_b == [4, 3]
    assert digest_a == digest_b
    assert clean_a == clean_b
    # Round-trip: the clean copy re-parses to the same digest and bytes.
    again = write_png(tmp_path / "c.png", raster=None)
    again.write_bytes(clean_a)
    assert br.picture(tmp_path / "c.png") == (size_a, digest_a, clean_a)


def test_picture_8bit_and_expanded_16bit_share_identity(tmp_path):
    width, height, stride = 4, 2, 3
    raster8 = bytes((x * 5 + y) % 256 for y in range(height) for x in range(width * stride))
    a = write_png(tmp_path / "a.png", depth=8, height=2, raster=raster8)
    raster16 = b"".join(bytes((v, v)) for v in raster8)  # exact 16-bit expansion
    b = write_png(tmp_path / "b.png", depth=16, height=2, raster=raster16)
    assert br.picture(a)[1] == br.picture(b)[1]


def test_picture_rejects_invalid_pngs(tmp_path):
    # Build an RGBA raster whose alpha is 128 on every pixel.
    width, height = 4, 2
    rgba = b"".join(bytes((x, y, 90, 128)) for y in range(height) for x in range(width))
    path = write_png(tmp_path / "alpha.png", height=2, color=6, raster=rgba)
    with pytest.raises(ValueError, match="Flatten transparent"):
        br.picture(path)
    interlaced = write_png(tmp_path / "inter.png", interlace=1)
    with pytest.raises(ValueError, match="non-interlaced"):
        br.picture(interlaced)
    huge = write_png(tmp_path / "huge.png", ihdr_dims=(100000, 100000))
    with pytest.raises(ValueError, match="megapixels"):
        br.picture(huge)
    broken = bytearray(write_png(tmp_path / "broken.png").read_bytes())
    broken[-6] ^= 0xFF  # corrupt the IEND CRC
    (tmp_path / "broken.png").write_bytes(bytes(broken))
    with pytest.raises(ValueError, match="checksum"):
        br.picture(tmp_path / "broken.png")


# ---------------------------------------------------------------------------
# Still flow: prepare -> brief -> record -> approved -> verified delivery
# ---------------------------------------------------------------------------

def still_flow(tmp_path):
    log = tmp_path / "shot.log.json"
    png = write_png(tmp_path / "render.png")
    prepared = br.prepare_round(str(log), "still", [(1, str(png))])
    assert prepared["pictures"] == ["A.png"]
    assert "Inspect only the supplied image" in prepared["brief"]
    packet = Path(prepared["packet"])
    assert [p.name for p in sorted(packet.iterdir())] == ["A.png"]
    report = write_report(tmp_path, "report-01.json", pass_report("A"))
    br.record(str(log), packet, "r01", report)
    return log, png, packet


def test_still_pass_round_reaches_approved(tmp_path):
    log, png, packet = still_flow(tmp_path)
    out = br.status(str(log))
    assert out["state"] == "approved"
    out = br.status(str(log), still=[str(png)])
    assert out["verified_pixels"] is True
    handoff = br.status(str(log), handoff=True)
    assert handoff["rounds"][0]["overall"] == "pass"
    assert "packet" not in handoff["rounds"][0] and "pixels" not in handoff["rounds"][0]


def test_still_delivery_pixel_mismatch_detected(tmp_path):
    log, png, packet = still_flow(tmp_path)
    other = write_png(tmp_path / "other.png", raster=bytes(range(36)))
    with pytest.raises(ValueError, match="differs from the reviewed"):
        br.status(str(log), still=[str(other)])


# ---------------------------------------------------------------------------
# Failure -> repair loop: unchanged pixels can never clear a failure
# ---------------------------------------------------------------------------

def test_failed_pixels_cannot_be_resubmitted(tmp_path):
    log = tmp_path / "shot.log.json"
    png_a = write_png(tmp_path / "v1.png")
    br.prepare_round(str(log), "still", [(1, str(png_a))])
    report = write_report(tmp_path, "report-01.json", fail_report("A"))
    out = br.record(str(log), _packet(log), "r01", report)
    assert out["state"] == "needs_changes"
    assert out["repair"]["findings"][0]["picture"] == "A"
    # Same pixels again -> whole-set duplicate rejected.
    with pytest.raises(ValueError, match="already been reviewed"):
        br.prepare_round(str(log), "still", [(1, str(png_a))], changes=["recrop"])
    # Re-encoded identical pixels (new file, metadata added) -> same rejection.
    png_meta = write_png(tmp_path / "v1_meta.png", extra_chunks=[(b"tEXt", b"Comment\x00same")])
    with pytest.raises(ValueError, match="repeats a failed picture|already been reviewed"):
        br.prepare_round(str(log), "still", [(1, str(png_meta))], changes=["same picture"])
    # Genuinely changed pixels + change note, but the first reviewer's alias
    # can never come back (checked before the log is saved).
    png_b = write_png(tmp_path / "v2.png", raster=bytes(range(36)))
    prepared = br.prepare_round(str(log), "still", [(1, str(png_b))], changes=["Moved the key light beside the window"])
    report2 = write_report(tmp_path, "report-02.json", pass_report("A"))
    with pytest.raises(ValueError, match="fresh independent reviewer"):
        br.record(str(log), Path(prepared["packet"]), "r01", report2)
    out = br.record(str(log), Path(prepared["packet"]), "r02", report2)
    assert out["state"] == "approved"


def _packet(log_path):
    import json as _json
    log = _json.loads(Path(log_path).read_text(encoding="utf-8"))
    return Path(log["rounds"][-1]["packet"])


# ---------------------------------------------------------------------------
# Report validation rules
# ---------------------------------------------------------------------------

def test_report_validation_rejects_lazy_evidence(tmp_path):
    log = tmp_path / "shot.log.json"
    png = write_png(tmp_path / "r.png")
    br.prepare_round(str(log), "still", [(1, str(png))])
    report = pass_report("A")
    report["reason"] = "looks good"
    path = write_report(tmp_path, "bad1.json", report)
    with pytest.raises(ValueError, match="specific visible evidence"):
        br.record(str(log), _packet(log), "r01", path)
    # Verdict conflict: one rendered check but a pass verdict.
    report = pass_report("A")
    report["pictures"]["A"]["frame"] = ["rendered", "the rim highlight follows no visible lamp"]
    report["pictures"]["A"]["verdict"] = "pass"
    path = write_report(tmp_path, "bad2.json", report)
    with pytest.raises(ValueError, match="conflicts"):
        br.record(str(log), _packet(log), "r01", path)
    # Duplicate JSON key anywhere -> rejected before it can overwrite a vote.
    dup = (
        '{"pictures":{"A":{"first":"a wide interior shot","frame":["photographic","xx"],'
        '"subject":["photographic","yy"],"elsewhere":["photographic","zz"],'
        '"verdict":"pass","verdict":"fail"}},"reason":"rational","preserve":"pp",'
        '"reconsider":"cc","confidence":50,"overall":"pass","findings":[]}'
    )
    path = tmp_path / "dup.json"
    path.write_text(dup, encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate JSON field"):
        br.record(str(log), _packet(log), "r01", str(path))


def test_findings_must_cover_failed_pictures(tmp_path):
    log = tmp_path / "set.log.json"
    a = write_png(tmp_path / "a.png")
    b = write_png(tmp_path / "b.png", raster=bytes(range(36)))
    br.prepare_round(str(log), "sequence", [(24, str(a)), (81, str(b))])
    report = fail_report(["A", "B"], failed_labels=["B"])
    report["findings"] = []  # the failed picture B is left uncovered
    path = write_report(tmp_path, "bad.json", report)
    with pytest.raises(ValueError, match="Cover every failed picture"):
        br.record(str(log), _packet(log), "r01", path)


# ---------------------------------------------------------------------------
# Human decisions stay separate from the blind verdict
# ---------------------------------------------------------------------------

def test_human_accept_and_revise(tmp_path):
    log, png, packet = still_flow(tmp_path)
    # ask on an approved round -> awaiting_human; accept ends refinement.
    out = br.ask_human(str(log), packet)
    assert out["state"] == "awaiting_human" and out["question"]
    out = br.human_decision(str(log), 1, "accept")
    assert out["state"] == "accepted" and out["blind_verdict"] == "pass"
    # A second decision for the same round is rejected.
    with pytest.raises(ValueError, match="already recorded"):
        br.human_decision(str(log), 1, "revise")
    # A failed round revised by the user reopens repairs.
    log2 = tmp_path / "shot2.log.json"
    png2 = write_png(tmp_path / "r2.png")
    br.prepare_round(str(log2), "still", [(1, str(png2))])
    br.record(str(log2), _packet(log2), "r01", write_report(tmp_path, "rep.json", fail_report("A")))
    out = br.human_decision(str(log2), 1, "revise", feedback="Soften the overhead light")
    assert out["state"] == "needs_changes"
    assert out["repair"]["user_feedback"] == "Soften the overhead light"


def test_human_decision_needs_a_recorded_round(tmp_path):
    log = tmp_path / "shot.log.json"
    png = write_png(tmp_path / "r.png")
    br.prepare_round(str(log), "still", [(1, str(png))])
    with pytest.raises(ValueError, match="Record the blind review first"):
        br.human_decision(str(log), 1, "accept")


# ---------------------------------------------------------------------------
# Modes, checkpoints and tracked inputs
# ---------------------------------------------------------------------------

def test_views_lock_per_view_sizes(tmp_path):
    log = tmp_path / "world.log.json"
    v1 = write_png(tmp_path / "wide.png", width=6, height=3)
    v2 = write_png(tmp_path / "phone.png", width=3, height=6, raster=bytes(range(54)))
    prepared = br.prepare_round(str(log), "views", [(1, str(v1)), (2, str(v2))])
    assert '"continuity"' in br.brief(str(log), prepared["packet"], report_format=True)["brief"]
    # A changed view size on the next round is rejected.
    br.record(str(log), Path(prepared["packet"]), "r01",
              write_report(tmp_path, "rep.json", fail_report(["A", "B"], failed_labels=["B"])))
    v2b = write_png(tmp_path / "phone2.png", width=4, height=6, raster=bytes(range(72)))
    with pytest.raises(ValueError, match="dimensions"):
        br.prepare_round(str(log), "views", [(1, str(v1)), (2, str(v2b))], changes=["resize"])


def test_checkpoint_keep_pins_the_base_round(tmp_path):
    log = tmp_path / "shot.log.json"
    png = write_png(tmp_path / "v1.png")
    br.prepare_round(str(log), "still", [(1, str(png))])
    br.record(str(log), _packet(log), "r01", write_report(tmp_path, "rep1.json", fail_report("A")))
    br.keep(str(log), 1, "edit-01", "window light along the rim",
            "the tire floats but the axle alignment holds")
    png2 = write_png(tmp_path / "v2.png", raster=bytes(range(36)))
    # Without --base-round the pinned checkpoint blocks preparation.
    with pytest.raises(ValueError, match="base round"):
        br.prepare_round(str(log), "still", [(1, str(png2))], changes=["Lowered the wheel"])
    prepared = br.prepare_round(str(log), "still", [(1, str(png2))], changes=["Lowered the wheel"], base_round=1)
    assert Path(prepared["packet"]).is_dir()


def test_tracked_inputs_block_changed_files(tmp_path):
    log = tmp_path / "shot.log.json"
    png = write_png(tmp_path / "r.png")
    scene = tmp_path / "scene.json"
    scene.write_text("{}", encoding="utf-8")
    br.prepare_round(str(log), "still", [(1, str(png))], inputs=[("stage", str(scene))])
    br.record(str(log), _packet(log), "r01", write_report(tmp_path, "rep.json", pass_report("A")))
    out = br.status(str(log), inputs=[("stage", str(scene))])
    assert out["verified_inputs"] == ["stage"]
    scene.write_text('{"moved": 1}', encoding="utf-8")
    with pytest.raises(ValueError, match="Changed since review"):
        br.status(str(log), inputs=[("stage", str(scene))])


def test_reviewer_alias_and_transition_guards(tmp_path):
    log = tmp_path / "shot.log.json"
    png = write_png(tmp_path / "r.png")
    prepared = br.prepare_round(str(log), "still", [(1, str(png))])
    # Recording twice on one pending round is refused after the first save.
    br.record(str(log), Path(prepared["packet"]), "r01", write_report(tmp_path, "rep.json", pass_report("A")))
    with pytest.raises(ValueError, match="Prepare a round"):
        br.record(str(log), Path(prepared["packet"]), "r02", write_report(tmp_path, "rep2.json", pass_report("A")))
    # A passing round cannot be kept as a repair base without a user revision.
    with pytest.raises(ValueError, match="Only select a base"):
        br.keep(str(log), 1, "src", "cue", "because")


# ---------------------------------------------------------------------------
# CLI contract
# ---------------------------------------------------------------------------

def test_cli_status_exit_codes(tmp_path):
    log = tmp_path / "shot.log.json"
    result = run_cli("status", str(log))
    assert result.returncode == 2 and "Review check failed" in result.stderr
    png = write_png(tmp_path / "r.png")
    prep = br.prepare_round(str(log), "still", [(1, str(png))])
    result = run_cli("status", str(log))
    assert result.returncode == 1 and json.loads(result.stdout)["state"] == "pending"
    result = run_cli("brief", str(log), "--packet", prep["packet"])
    assert result.returncode == 0 and "Inspect only the supplied image" in json.loads(result.stdout)["brief"]
    br.record(str(log), Path(prep["packet"]), "r01",
              write_report(tmp_path, "rep.json", pass_report("A")))
    result = run_cli("status", str(log), "--still", str(png))
    assert result.returncode == 0 and json.loads(result.stdout)["state"] == "approved"
