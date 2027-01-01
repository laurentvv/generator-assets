#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Blind review log: anonymous packets, structured verdicts and repair history.

Keeps an independent "would a camera there have captured this?" verdict separate
from the builder and from user acceptance. One private log per composition,
film or interactive route; every round is an anonymous packet (A/B/C PNGs,
metadata stripped, pixel-hashed) reviewed by exactly one fresh reviewer with no
project context. The user's validation verdict (page_validation.html) is logged
separately via `ask` / `human` — never merged into the blind packet.

Ported from github.com/Haoming9527/realistic (MIT), skills/realistic/scripts/
blind_review + review.py, adapted 2026-12-31 (/pepites): neutral briefs are
embedded as constants instead of sliced from a reference markdown, the legacy
v1 log schema and its migration branches are dropped, and the public functions
take plain keyword arguments so tests and workflows can drive the state machine
without argparse. CLI: scripts/blind_review.py.

Pipeline slot (user rule 2026-12-31 "user-validated needs real renders + a
verdict on a validation page"): renders -> prepare packet -> fresh independent
sub-agent (ZCode Agent tool) answers the neutral brief -> record the JSON
report -> on pass, show the SAME pixels on the validation page -> `human
accept`. A blind failure keeps the round open for repairs; unchanged pixels can
never be resubmitted (per-view and whole-set digest guards).

Log states: pending (awaiting reviewer) -> approved (blind pass) |
needs_changes (blind fail, or user asked for revisions) | awaiting_human ->
accepted (user accepted, even after a blind fail). `status` exits 0 only for
approved / accepted; exit 1 = open round; exit 2 = invalid input or transition.
"""

import hashlib
import json
import os
import re
import shutil
import struct
import tempfile
import zlib
from pathlib import Path

# ---------------------------------------------------------------------------
# Shared validation helpers
# ---------------------------------------------------------------------------

LABEL = re.compile(r"[A-Za-z0-9_.-]{1,64}")
DIGEST = re.compile(r"[0-9a-f]{64}")

SCHEMA = "generator-assets-blind-review-v1"
READY = ("approved", "accepted")

CHECKS = ("frame", "subject", "elsewhere")
DETAILS = ("explanation", "suggested_repair", "verification")
REPORT = {
    "pictures",
    "reason",
    "preserve",
    "reconsider",
    "confidence",
    "overall",
    "findings",
}

PLACEHOLDERS = {
    "n a",
    "na",
    "none",
    "unknown",
    "todo",
    "tbd",
    "ok",
    "yes",
    "no",
    "looks good",
    "looks real",
    "no issues",
    "pass",
    "fail",
    "photographic",
    "rendered",
    "consistent",
    "broken",
    "inconclusive",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def review_text(value):
    require(isinstance(value, str) and value.strip(), "Supply nonempty review text")
    return value.strip()


def note(text):
    text = review_text(text)
    require(len(text) <= 400, "Each note needs 1 to 400 characters")
    return text


def unique_keys(pairs):
    """Reject duplicate votes or fields at any depth, before JSON can overwrite them."""
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def evidence(value):
    """Catch empty answers and obvious placeholders. Only a reviewer can assess meaning."""
    words = " ".join(re.findall(r"[^\W_]+", review_text(value).casefold()))
    require(words and words not in PLACEHOLDERS, "Supply specific visible evidence")
    return words


# ---------------------------------------------------------------------------
# Neutral reviewer briefs (embedded — adapted from the source project's
# blind-review.md, MIT; the reviewer receives ONLY this text and the packet)
# ---------------------------------------------------------------------------

BRIEF_STILL = """Inspect only the supplied image. Before looking for flaws, describe the apparent \
place, conditions and activity without guessing the creator. At normal viewing size, say what you \
notice first and which visible cues establish place, scale and light. Name the strongest cue worth \
preserving. Then check native resolution. Take the depicted premise as given, even if impossible. \
Does everything look photographed together? Trace how elements affect one another through weight, \
contact, shadows or reflected light. Would you judge it a genuine camera photograph or artificial \
CGI from its appearance? Be highly critical. Explain the verdict using visible evidence about \
scale, construction, surfaces, light, wear and optics. If it falls short, rank three to five \
visible tells by their impact on the whole picture, fewer if fewer are present. For each give the \
precise location, what you see, why it differs from a plausible photograph, one specific physical \
repair that keeps the composition and premise, and what should look different there after repair. \
Distinguish observation from possible cause. If it passes, identify which difficult details hold \
up. If you cannot decide, say what remains uncertain. Give a percentage (0-100%) for your \
subjective confidence in your verdict and state what specific visible evidence would change your \
mind. Do not infer origin from filenames or surroundings, read other files, change the image, \
consult others or create images."""

BRIEF_SET = """Independently inspect only the supplied pictures. Before looking for flaws, describe \
the apparent place, conditions and activity without guessing the creator. At normal viewing size, \
say what you notice first, what establishes scale and light and which cue to preserve across the \
set. Then check native detail. Take the depicted premise as given, even if impossible. Does \
everything look photographed together? Trace how elements affect one another through weight, \
contact, shadows or reflected light. Check continuity across views, allowing for changes in \
viewpoint and time. For each picture and the set overall choose "genuine live-action footage" or \
"artificial CGI" on visual appearance. Be highly critical about proportions, materials, light, \
evidence of use and optics. Give a brief reason for each verdict. If a view is inconclusive, say \
why. If the set falls short, rank only the three to five most decisive visible tells. Report fewer \
if fewer are visible. For each finding identify the picture and exact location, describe the \
visible evidence, explain in detail why it breaks the illusion and what a camera would likely show \
there. Separate what you see from hypotheses about the cause. Suggest a specific physical \
correction that preserves the composition and premise, and describe an observable check for the \
same view. If all pass, explain which difficult details look convincing and any limits of a still \
judgment. Give a percentage (0-100%) for your subjective confidence in the overall verdict and \
state what specific visible evidence would change your mind. Do not infer the source from \
filenames or surroundings, read code or other files, change the pictures, create images or consult \
anyone else."""

BRIEF_REPORT_FORMAT = """Format your existing review as JSON. Preserve your verdicts, observations \
and confidence. Use only visible evidence from the supplied pictures. Leave unsupported judgments \
inconclusive. In "pictures" key each picture by letter. Give each a "first" impression string, \
then "frame", "subject" and "elsewhere" each as [judgment, specific visible evidence] for the full \
picture, a difficult detail on the subject and a separate area. Use distinct observations and \
judge each as "photographic", "rendered" or "inconclusive". Give each picture a "verdict" of \
"pass", "fail" or "inconclusive". At the top level include "reason", "preserve" (strongest cue), \
"reconsider" (what would change your mind), "confidence" (numeric percentage), "overall" (pass, \
fail or inconclusive) and "findings" (a ranked array). For each finding include "picture" \
(letter), "issue" (location and observation), "explanation" (expected appearance and possible \
cause), "suggested_repair" and "verification" (visible change to check). Cover every failed \
picture. Use an empty array if there are no findings. Return JSON only."""

BRIEF_CONTINUITY_APPEND = """Include "continuity" at the top level as [judgment, specific \
cross-view evidence]. Use "consistent", "broken" or "inconclusive". Include the limits of stills \
in your reason."""


def brief_for_report(log, report_format=False):
    """Neutral question and picture labels, with no production context attached."""
    pictures = [f"{label}.png" for label in log["frames"]]
    if len(pictures) > 1:
        base = BRIEF_SET
    else:
        base = BRIEF_STILL
    if report_format:
        base = f"{BRIEF_REPORT_FORMAT}\n\n{BRIEF_CONTINUITY_APPEND}" if len(pictures) > 1 else BRIEF_REPORT_FORMAT
    return {"pictures": pictures, "brief": base}


# ---------------------------------------------------------------------------
# PNG canonicalization: validate, strip every ancillary chunk, pixel-hash
# ---------------------------------------------------------------------------

PNG = b"\x89PNG\r\n\x1a\n"


def _chunk(tag, data):
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data))
    )


def _unfilter(row, previous, stride, mode):
    """Undo the PNG row predictor before comparing pixel content."""
    require(0 <= mode <= 4, "Invalid PNG filter")
    if mode == 0:
        return
    for i, value in enumerate(row):
        left = row[i - stride] if i >= stride else 0
        above = previous[i]
        if mode == 1:
            prediction = left
        elif mode == 2:
            prediction = above
        elif mode == 3:
            prediction = (left + above) // 2
        else:
            corner = previous[i - stride] if i >= stride else 0
            p = left + above - corner
            a, b, c = abs(p - left), abs(p - above), abs(p - corner)
            prediction = left if a <= b and a <= c else above if b <= c else corner
        row[i] = (value + prediction) & 255


def picture(path):
    """Repack one flattened, display-ready PNG with only essential chunks.

    Returns ([width, height], sha256-of-decoded-pixels, clean_png_bytes). An
    8-bit sample and its exact 16-bit expansion share the same digest, and all
    metadata chunks (EXIF, ICC, text, timing, APNG) are dropped, so a renamed
    re-encode of the same pixels verifies as the reviewed image.
    """
    data = Path(path).read_bytes()
    require(data.startswith(PNG) and data[12:16] == b"IHDR", "Expected a PNG still")
    offset, compressed = len(PNG), bytearray()
    while True:
        length, tag = struct.unpack_from(">I4s", data, offset)
        end = offset + 8 + length
        crc = struct.unpack_from(">I", data, end)[0]
        body = data[offset + 8 : end]
        require(crc == zlib.crc32(tag + body), "PNG checksum mismatch")
        if tag == b"IHDR":
            require(offset == len(PNG), "Duplicate PNG header")
            w, h, depth, color, compression, filtering, interlace = struct.unpack(
                ">IIBBBBB", body
            )
            require(
                0 < w * h <= 64_000_000, "Invalid picture size or over 64 megapixels"
            )
            require(
                depth in (8, 16)
                and color in (2, 6)
                and not (compression or filtering or interlace),
                "Export a non-interlaced 8 or 16 bit RGB or opaque RGBA PNG",
            )
        elif tag == b"IDAT":
            compressed.extend(body)
        elif tag == b"IEND":
            require(not body and end + 4 == len(data), "Expected one complete PNG")
            break
        else:
            require(
                tag not in (b"acTL", b"fcTL", b"fdAT", b"tRNS")
                and (tag == b"PLTE" or tag[:1].islower()),
                "Use a flattened, static PNG",
            )
        offset = end + 4

    sample = depth // 8
    stride = (4 if color == 6 else 3) * sample
    pitch = w * stride + 1
    decoder = zlib.decompressobj()
    raw = decoder.decompress(compressed, h * pitch + 1)
    require(
        len(raw) == h * pitch and decoder.eof and not decoder.unused_data,
        "Invalid PNG raster",
    )
    previous = bytes(pitch - 1)
    output, digest = bytearray(), hashlib.sha256()
    for start in range(0, len(raw), pitch):
        row = bytearray(raw[start + 1 : start + pitch])
        _unfilter(row, previous, stride, raw[start])
        previous = row
        if color == 6:
            rgb = bytearray(w * sample * 3)
            for i in range(sample * 3):
                rgb[i :: sample * 3] = row[i::stride]
            for i in range(sample * 3, stride):
                require(
                    row[i::stride] == b"\xff" * w, "Flatten transparent pixels first"
                )
            row = rgb
        output.append(0)
        output.extend(row)
        if depth == 8:
            # An 8-bit sample and its exact 16-bit expansion have the same identity.
            expanded = bytearray(len(row) * 2)
            expanded[::2] = expanded[1::2] = row
            row = expanded
        digest.update(row)
    header = struct.pack(">IIBBBBB", w, h, depth, 2, 0, 0, 0)
    clean = (
        PNG
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(output))
        + _chunk(b"IEND", b"")
    )
    return [w, h], digest.hexdigest(), clean


def fingerprint(files):
    """Hash explicitly supplied local files. Never open a path taken from a log."""
    result = {}
    for label, filename in files:
        require(LABEL.fullmatch(label), "Use a short input label")
        require(label not in result, "Use distinct input labels")
        path = Path(filename)
        require(
            path.is_file() and path.stat().st_size > 0,
            f"Missing or empty input {label}",
        )
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for part in iter(lambda: stream.read(2**20), b""):
                digest.update(part)
        result[label] = digest.hexdigest()
    return result


def verify_inputs(expected, files):
    require(
        expected.keys() == {k for k, _ in files},
        "Supply the same --input labels used to prepare this set",
    )
    found = fingerprint(files)
    changed = [k for k in expected if expected[k] != found[k]]
    require(not changed, "Changed since review preparation: " + ", ".join(changed))
    return sorted(found)


# ---------------------------------------------------------------------------
# Report validation: derive verdicts from evidence, independent of confidence
# ---------------------------------------------------------------------------

def _assessment(pair, positive, negative):
    require(
        isinstance(pair, list)
        and len(pair) == 2
        and pair[0] in (positive, negative, "inconclusive"),
        f"Expected [judgment, evidence] with {positive}, {negative} or inconclusive",
    )
    return pair[0], evidence(pair[1])


def _decision(votes, negative):
    if negative in votes:
        return "fail"
    return "inconclusive" if "inconclusive" in votes else "pass"


def validate_report(report, frames):
    """Derive decisions from the weakest observation, independent of confidence."""
    fields = REPORT | ({"continuity"} if len(frames) > 1 else set())
    require(
        isinstance(report, dict) and report.keys() == fields,
        "Expected exactly these report fields: " + ", ".join(sorted(fields)),
    )
    pictures = report["pictures"]
    require(
        isinstance(pictures, dict) and pictures.keys() == frames.keys(),
        "Assess each supplied picture by letter",
    )
    for key in ("reason", "preserve", "reconsider"):
        evidence(report[key])
    views = {}
    observations = set()
    for label, view in pictures.items():
        require(
            isinstance(view, dict) and view.keys() == {"first", *CHECKS, "verdict"},
            f"{label} needs first, frame, subject, elsewhere and verdict",
        )
        evidence(view["first"])
        checks = [_assessment(view[k], "photographic", "rendered") for k in CHECKS]
        details = frozenset(text for _, text in checks)
        require(
            len(details) == len(CHECKS),
            f"{label} needs distinct evidence for each check",
        )
        require(
            details not in observations,
            f"{label} repeats another picture's entire assessment",
        )
        observations.add(details)
        views[label] = _decision([vote for vote, _ in checks], "rendered")
        require(
            view["verdict"] == views[label],
            f"{label} verdict conflicts with its checks",
        )
    votes = list(views.values())
    continuity = None
    if len(frames) > 1:
        continuity, _ = _assessment(report["continuity"], "consistent", "broken")
        votes.append(_decision([continuity], "broken"))
    expected = _decision(votes, "fail")
    require(expected != "inconclusive", "Inconclusive review remains pending")
    require(
        report["overall"] == expected, "Overall verdict conflicts with the evidence"
    )
    covered = set()
    require(isinstance(report["findings"], list), "Expected a findings array")
    for finding in report["findings"]:
        require(
            isinstance(finding, dict)
            and finding.keys() == {"picture", "issue", *DETAILS}
            and finding["picture"] in frames,
            "Provide a complete finding for a supplied picture",
        )
        for key in ("issue", *DETAILS):
            evidence(finding[key])
        covered.add(finding["picture"])
    failed = {label for label, verdict in views.items() if verdict == "fail"}
    require(failed <= covered, "Cover every failed picture in the findings")
    require(
        continuity == "broken" or covered <= failed,
        "Only a continuity break can justify a finding on a picture that did not fail",
    )
    return views


def validate_verdict(entry, frames, still):
    """Apply the same rules to a new decision and to a saved one."""
    verdict, views, findings = entry["overall"], entry["views"], entry["findings"]
    require(verdict in ("pass", "fail"), "Invalid overall verdict")
    if "confidence" in entry:
        confidence = entry["confidence"]
        require(
            type(confidence) in (int, float) and 0 <= confidence <= 100,
            "Confidence must be a percentage from 0 to 100",
        )
    require(
        isinstance(views, dict)
        and views.keys() == frames.keys()
        and all(v in ("pass", "fail", "inconclusive") for v in views.values()),
        "Supply one verdict per picture",
    )
    require(isinstance(findings, list), "Invalid findings")
    review_text(entry.get("reason"))
    if still:
        require(views["A"] == verdict, "The single verdict must agree")
    if verdict == "pass":
        require(
            all(v == "pass" for v in views.values()) and not findings,
            "Every picture must pass without findings",
        )
    else:
        # A set can fail on continuity even if every individual picture passed.
        require(1 <= len(findings) <= 5, "Record one to five concrete findings")
    for finding in findings:
        require(
            isinstance(finding, dict) and finding["picture"] in frames,
            "Tie each finding to A, B or C in this set",
        )
        for key in ("issue", *DETAILS):
            review_text(finding.get(key))


# ---------------------------------------------------------------------------
# Log history: full re-validation on every load (tamper detection)
# ---------------------------------------------------------------------------

def round_state(entry):
    """A user may accept a failed preview or request changes to a passing one."""
    if "human" not in entry:
        return "approved" if entry["overall"] == "pass" else "needs_changes"
    human = entry["human"]
    require(
        isinstance(human, dict) and human.keys() <= {"decision", "feedback"},
        "Invalid human review",
    )
    decision = human.get("decision")
    require(decision in ("pending", "accept", "revise"), "Invalid user decision")
    if "feedback" in human:
        require(decision != "pending", "Feedback requires a user decision")
        note(human["feedback"])
    if decision == "pending":
        return "awaiting_human"
    return "accepted" if decision == "accept" else "needs_changes"


def baseline(rounds):
    """The last explicit choice persists until the builder replaces it."""
    return next((r["checkpoint"] for r in reversed(rounds) if "checkpoint" in r), None)


def check_revision_inputs(rounds, base, inputs):
    """Inherit tracked labels from the actual base, excluding discarded attempts."""
    previous = rounds[base - 1].get("inputs", {}) if base else {}
    require(
        isinstance(inputs, dict)
        and previous.keys() <= inputs.keys()
        and all(LABEL.fullmatch(k) and DIGEST.fullmatch(v) for k, v in inputs.items()),
        "Invalid or missing input fingerprints",
    )


def picture_sizes(log):
    """Map every label to its locked dimensions; film frames share one size."""
    if log.get("mode") == "views":
        sizes = log["sizes"]
        require(
            "size" not in log
            and isinstance(sizes, dict)
            and sizes.keys() == log["frames"].keys(),
            "Expected one size per numbered view",
        )
        return sizes
    require("sizes" not in log, "A photograph or sequence has one fixed size")
    return dict.fromkeys(log["frames"], log["size"])


def minimum_id(mode):
    """Film frames may start at zero. Number interactive views from one."""
    return 0 if mode == "sequence" else 1


def state(log):
    """Validate the private history, without opening any path stored in it."""
    require(
        isinstance(log, dict)
        and log.get("schema") == SCHEMA
        and log.get("rounds"),
        "Invalid review log",
    )
    frames = log["frames"]
    mode = log.get("mode", "sequence")
    still = mode == "still"
    require(
        isinstance(frames, dict)
        and list(frames) == list("ABC"[: len(frames)])
        and all(type(v) is int and v >= minimum_id(mode) for v in frames.values())
        and len(set(frames.values())) == len(frames)
        and (
            frames == {"A": 1}
            if still
            else mode in ("sequence", "views") and len(frames) in (2, 3)
        ),
        "Expected one photograph or two or three numbered frames or views",
    )
    for size in picture_sizes(log).values():
        require(
            isinstance(size, list)
            and len(size) == 2
            and all(type(v) is int and v > 0 for v in size)
            and size[0] * size[1] <= 64_000_000,
            "Invalid review dimensions",
        )
    rounds = log["rounds"]
    require(
        isinstance(rounds, list)
        and rounds
        and all(isinstance(r, dict) for r in rounds),
        "Invalid review history",
    )
    reviewers, sets, rejected = set(), set(), set()
    selected = None
    current = None
    for i, entry in enumerate(rounds):
        if selected is not None or "base_round" in entry:
            require(
                type(entry.get("base_round")) is int
                and entry["base_round"] == selected,
                "Use keep to select a checkpoint and match it with the base round",
            )
        pixels, changes = entry["pixels"], entry["changes"]
        require(
            isinstance(pixels, list)
            and len(pixels) == len(frames)
            and all(DIGEST.fullmatch(d) for d in pixels),
            "Expected a pixel digest per view",
        )
        group = frozenset(pixels)
        require(len(group) == len(frames), "Choose distinct pictures for each view")
        require(group not in sets, "This entire picture set has already been reviewed")
        sets.add(group)
        for label, digest in zip(frames, pixels):
            require(digest not in rejected, f"View {label} repeats a failed picture")
        require(
            isinstance(changes, list) and bool(changes) == bool(i),
            "Describe changes for each revision after the first round",
        )
        for change in changes:
            note(change)
        check_revision_inputs(rounds, selected or i, entry.get("inputs", {}))
        if "overall" not in entry:
            require(
                i == len(rounds) - 1
                and not (
                    REPORT | {"continuity", "views", "reviewer", "human", "checkpoint"}
                ).intersection(entry),
                "Only the last round may be pending and its verdict must be empty",
            )
            return "pending"
        alias = entry["reviewer"]
        require(LABEL.fullmatch(alias), "Use a short reviewer alias")
        require(alias.casefold() not in reviewers, "Use a fresh independent reviewer")
        reviewers.add(alias.casefold())
        validate_verdict(entry, frames, still)
        report = {k: v for k, v in entry.items() if k in REPORT or k == "continuity"}
        require(
            validate_report(report, frames) == entry["views"],
            "Saved votes disagree with the report",
        )
        current = round_state(entry)
        if "checkpoint" in entry:
            choice = entry["checkpoint"]
            require(
                isinstance(choice, dict)
                and choice.keys() == {"round", "source", "protect", "evidence"}
                and type(choice["round"]) is int
                and 1 <= choice["round"] <= i + 1,
                "Choose a reviewed checkpoint from this history",
            )
            # Earlier rounds already required changes. A pass can enter repairs
            # only on an explicit user request, even when it pins an older base.
            require(
                entry["overall"] == "fail" or current == "needs_changes",
                "A passing round requires a user revision request before keep",
            )
            selected = choice["round"]
            for key in ("source", "protect", "evidence"):
                note(choice[key])
        require(
            i == len(rounds) - 1 or current == "needs_changes",
            "An earlier round is already approved or awaiting the user",
        )
        rejected.update(
            d for k, d in zip(frames, pixels) if entry["views"][k] == "fail"
        )
    return current


def save(path, log):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / "log"
        temp.write_text(
            json.dumps(log, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass  # best effort on filesystems without Unix permissions
        os.replace(temp, path)


def load_log(path):
    path = Path(path)
    if path.exists():
        log = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
        require(
            isinstance(log, dict)
            and log.get("schema") == SCHEMA
            and log.get("rounds"),
            "Invalid review log",
        )
        return log
    return None


# ---------------------------------------------------------------------------
# Packet preparation and verification
# ---------------------------------------------------------------------------

def check_copies(folder, log):
    """Check only a directory explicitly supplied by the builder."""
    folder = Path(folder)
    labels = [f"{label}.png" for label in log["frames"]]
    require(
        folder.is_dir() and not folder.is_symlink(),
        "Expected a local picture directory",
    )
    require(
        sorted(p.name for p in folder.iterdir()) == labels,
        "Include only the anonymous pictures in this directory",
    )
    sizes = picture_sizes(log)
    for label, expected in zip(log["frames"], log["rounds"][-1]["pixels"]):
        name = f"{label}.png"
        path = folder / name
        require(path.is_file() and not path.is_symlink(), f"Expected a file for {name}")
        size, digest, clean = picture(path)
        require(
            size == sizes[label] and digest == expected,
            f"{name} differs from the prepared pixels",
        )
        require(
            path.read_bytes() == clean,
            f"Use the original anonymous copy of {name} with no added metadata",
        )
    return labels


def prepare_round(
    log_path,
    mode,
    candidates,
    changes=(),
    inputs=(),
    base_round=None,
    with_brief=True,
):
    """Prepare anonymous pictures once per finished round and append the round.

    mode: "still" (one PNG), "sequence" (2-3 film frames, same size, numbers
    >= 0) or "views" (2-3 interactive views, per-view size, numbers >= 1).
    candidates: list of (number, png_path) — for "still" a single (1, path).
    """
    log = load_log(log_path)
    if log is None:
        require(not changes, "Save changes for a revision")
        log = {"schema": SCHEMA, "rounds": []}
    if mode == "still":
        require(len(candidates) == 1, "Review one finished photograph at a time")
        mode_candidates = [(1, candidates[0][1])]
        unit = "frame"
    else:
        unit = "view" if mode == "views" else "frame"
        mode_candidates = candidates
        require(
            len(mode_candidates) in (2, 3),
            f"Supply exactly two or three {unit} NUMBER PNG pairs",
        )
    numbers = [int(n) for n, _ in mode_candidates]
    require(
        min(numbers) >= minimum_id(mode) and len(set(numbers)) == len(numbers),
        f"Use distinct {unit} numbers starting at {minimum_id(mode)} or higher",
    )
    require(
        len({Path(path).resolve() for _, path in mode_candidates}) == len(numbers),
        f"Supply a separate PNG for each {unit}",
    )
    frames = dict(zip("ABC", numbers))
    changes = [note(change) for change in changes]
    inputs_fingerprint = fingerprint(inputs)
    if log["rounds"]:
        require(mode == log.get("mode", "sequence"), "Keep the original review mode")
        require(
            state(log) == "needs_changes",
            "Only a round that needs changes can be followed by another",
        )
        require(frames == log["frames"], f"Keep the original {unit} numbers and order")
        require(changes, "Describe the corrections with a change note")
    choice = baseline(log["rounds"])
    require(
        base_round == (choice["round"] if choice else None),
        "Use keep to select a checkpoint and match it with the base round",
    )
    check_revision_inputs(log["rounds"], base_round or len(log["rounds"]), inputs_fingerprint)
    hashes = []
    packet = Path(tempfile.mkdtemp(prefix="blind-packet-"))
    try:
        for label, (_, path) in zip(frames, mode_candidates):
            size, digest, png = picture(path)
            if mode == "views":
                require(
                    log.setdefault("sizes", {}).setdefault(label, size) == size,
                    f"Keep the original dimensions of view {label}",
                )
            else:
                require(
                    log.setdefault("size", size) == size,
                    "Keep all picture dimensions identical",
                )
            (packet / f"{label}.png").write_bytes(png)
            hashes.append(digest)
        entry = {"packet": str(packet), "pixels": hashes, "changes": changes}
        if choice:
            entry["base_round"] = choice["round"]
        if inputs_fingerprint:
            entry["inputs"] = inputs_fingerprint
        log["rounds"].append(entry)
        if "mode" not in log:
            log["mode"] = mode
            log["frames"] = frames
        state(log)
        result = {"packet": str(packet), "pictures": [f"{key}.png" for key in frames]}
        if with_brief:
            result.update(brief_for_report(log))
        save(log_path, log)
    except BaseException:
        shutil.rmtree(packet, ignore_errors=True)
        raise
    return result


def brief(log_path, packet, report_format=False):
    """Return the matching question and labels, re-verifying the packet first."""
    log = load_log(log_path)
    require(log is not None, "Review log does not exist")
    require(state(log) == "pending", "Only a pending round needs a reviewer")
    check_copies(packet, log)
    return brief_for_report(log, report_format)


# ---------------------------------------------------------------------------
# Decisions
# ---------------------------------------------------------------------------

def record(log_path, packet, reviewer, report_path):
    """Record one fresh reviewer's structured JSON report for the pending round."""
    log = load_log(log_path)
    require(log is not None, "Review log does not exist")
    require(
        state(log) == "pending", "Prepare a round before recording its single verdict"
    )
    check_copies(packet, log)
    report = json.loads(
        Path(report_path).read_text(encoding="utf-8"), object_pairs_hook=unique_keys
    )
    views = validate_report(report, log["frames"])
    log["rounds"][-1].update(report, reviewer=reviewer, views=views)
    state(log)  # validates the updated history (fresh reviewer, transitions)
    save(log_path, log)
    return status(log_path, check=False)


def keep(log_path, round_no, source, protect, evidence_text, inputs=()):
    """Pin an editable starting point, never a verdict or an approval."""
    log = load_log(log_path)
    require(log is not None, "Review log does not exist")
    require(state(log) == "needs_changes", "Only select a base during repairs")
    rounds = log["rounds"]
    require(1 <= round_no <= len(rounds), "Choose an existing round")
    original = rounds[round_no - 1]
    verify_inputs(original.get("inputs", {}), inputs)
    rounds[-1]["checkpoint"] = {
        "round": round_no,
        "source": note(source),
        "protect": note(protect),
        "evidence": note(evidence_text),
    }
    state(log)
    save(log_path, log)
    return status(log_path, check=False)


def ask_human(log_path, packet):
    """Mark the current round as awaiting an explicit user decision."""
    log = load_log(log_path)
    require(log is not None, "Review log does not exist")
    current = state(log)
    require(current != "pending", "Record the blind review first")
    entry = log["rounds"][-1]
    require("human" not in entry, "This round already has a human review")
    check_copies(packet, log)
    entry["human"] = {"decision": "pending"}
    state(log)
    save(log_path, log)
    out = status(log_path, check=False)
    out["pictures"] = [f"{label}.png" for label in log["frames"]]
    out["question"] = "Use this version or make changes?"
    return out


def human_decision(log_path, round_no, decision, feedback=None):
    """Record an explicit user reply (accept ends refinement, revise reopens)."""
    log = load_log(log_path)
    require(log is not None, "Review log does not exist")
    current = state(log)
    require(current != "pending", "Record the blind review first")
    entry = log["rounds"][-1]
    require(round_no == len(log["rounds"]), "The reply is for a different round")
    require(
        "human" not in entry or current == "awaiting_human",
        "A user decision is already recorded for this round",
    )
    response = {"decision": decision}
    if feedback is not None:
        response["feedback"] = note(feedback)
    entry["human"] = response
    state(log)
    save(log_path, log)
    return status(log_path, check=False)


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

def status(log_path, still=None, inputs=(), handoff=False, check=True):
    """Current state with repair guidance; verifies delivered pixels and inputs.

    Internal callers (record / keep / ask / human) pass check=False: input
    fingerprinting and the still pixel match run only on an explicit status.
    """
    log = load_log(log_path)
    require(log is not None, "Review log does not exist")
    current = state(log)
    mode = log.get("mode", "sequence")
    dimensions = "sizes" if mode == "views" else "size"
    out = {
        "state": current,
        "round": len(log["rounds"]),
        "frames": log["frames"],
        dimensions: log[dimensions],
    }
    if mode != "sequence":
        out["mode"] = mode
    last = log["rounds"][-1]
    if current == "needs_changes":
        # Builder guidance only. Never include prior findings in an anonymous packet.
        out["repair"] = {
            "findings": last["findings"],
            "next": "Repair the cause, check the same view and a protected detail, "
            "then submit changed pixels to one fresh reviewer.",
        }
        feedback = last.get("human", {}).get("feedback")
        if feedback:
            out["repair"]["user_feedback"] = feedback
        choice = baseline(log["rounds"])
        if choice:
            original = log["rounds"][choice["round"] - 1]
            repair = out["repair"]
            repair["baseline"] = dict(choice)
            if original["overall"] == "pass":
                repair["baseline"]["blind_verdict"] = "pass"
                if "feedback" in original["human"]:
                    repair["baseline"]["user_feedback"] = original["human"]["feedback"]
            if original is not last:
                repair["baseline"]["findings"] = original["findings"]
                if last["overall"] == "pass":
                    repair["next"] = (
                        "To build on the passing version the user saw, select this "
                        "round with keep and use its number as the base round."
                    )
                else:
                    repair["next"] = (
                        "Compare the same views with the saved base. Keep this candidate "
                        "only if it fixes the fault and preserves the protected cue. "
                        "Otherwise restore the base and try a different repair."
                    )
    if "human" in last:
        out["blind_verdict"] = last["overall"]
        out["human_decision"] = last["human"]["decision"]
    if handoff:
        out["rounds"] = [
            {
                k: v
                for k, v in entry.items()
                if k not in ("packet", "pixels", "inputs", "checkpoint")
            }
            for entry in log["rounds"]
        ]
    elif current == "pending":
        out["packet"] = log["rounds"][-1]["packet"]
    if check and mode == "still" and still is not None:
        require(len(still) == 1, "Use one --still PNG to verify the exact photograph")
        size, digest, _ = picture(still[0])
        require(
            size == log["size"] and [digest] == log["rounds"][-1]["pixels"],
            "The photograph differs from the reviewed pixels",
        )
        out["verified_pixels"] = True
    if check:
        expected = log["rounds"][-1].get("inputs", {})
        if expected or inputs:
            out["verified_inputs"] = verify_inputs(expected, inputs)
    return out
