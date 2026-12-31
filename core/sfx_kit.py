#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Wyzowl SFX Kit: curated CC0 sound-effect library with placement metadata.

320 synthesised sound effects (48 kHz, 24-bit, CC0 1.0 — no credit required),
each described by machine-readable data (sounds.json): sync point, timing
envelope, loudness (matched LUFS scale), voiceover ducking amount, rate-fitting
bounds and layering hints. Source: github.com/wyzowl/sfx-kit (also
huggingface.co/datasets/wyzowl/sfx-kit), synthesised by code — no recordings,
no samples; every sound listened to and approved before release.

Adopted 2026-12-31 (/pepites wyzowl/sfx-kit): instant, deterministic,
loudness-matched effects that complement the SA3 generation engine (core
sfx_ia). The kit's placement methodology (GUIDE.md §2-4) is implemented here
so a sound can be placed programmatically, without reading the guide:

- **Find**: search_sounds() ranks records against a free-text on-screen moment
  (id / name / tags / use_for / description).
- **Place**: compute_placement() applies the kit's single rule
  ``start = moment − sync.at`` with rate fitting (rate = span_seconds ÷ moment
  length, clamped to adapt.rate — every time divides by the rate) and speech
  ducking (under_voiceover_db where the body overlaps the voiceover).
- **Verify**: files carry a sha256 in the data; get_sound() checks it.

The library is vendored at SFX_KIT_DIR (default C:\\Modeles_LLM\\sfx-kit-wyzowl,
67 MB, re-downloadable from the sources above) — third-party CC0 asset
library, not a model, but kept on the C: hot cache next to the other external
media stores.
"""

import difflib
import hashlib
import json
import os
import re

# Env override, same pattern as the web-assets DB path in core/config.py.
SFX_KIT_DIR = os.getenv("SFX_KIT_DIR", os.path.join("C:\\Modeles_LLM", "sfx-kit-wyzowl"))

_KIT_CACHE = {}


def load_kit(kit_dir=None) -> dict:
    """Loads the kit's sounds.json (cached per directory, once per process).

    Raises FileNotFoundError with a re-download hint when the library is
    absent (re-downloadable in seconds from the kit's sources).
    """
    racine = kit_dir or SFX_KIT_DIR
    if racine in _KIT_CACHE:
        return _KIT_CACHE[racine]
    path = os.path.join(racine, "sounds.json")
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"SFX Kit not found at '{racine}' — clone github.com/wyzowl/sfx-kit (or the "
            "HF dataset wyzowl/sfx-kit) and copy sounds/, sounds.json, sounds.schema.json, "
            "catalogue.md, analysis.json, GUIDE.md, README.md, LICENSE there, "
            "or point SFX_KIT_DIR at an existing copy."
        )
    with open(path, encoding="utf-8") as f:
        kit = json.load(f)
    _KIT_CACHE[racine] = kit
    return kit


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def get_sound(sound_id: str, kit_dir=None) -> dict:
    """Returns the record for an exact kit sound id, with its file verified.

    Adds ``abs_path`` (resolved WAV path) and ``sha256_match`` (file hash vs
    the sha256 recorded in the data — the kit's integrity promise). Unknown
    ids raise KeyError with the closest ids as suggestions.
    """
    kit = load_kit(kit_dir)
    records = {s["id"]: s for s in kit["sounds"]}
    if sound_id not in records:
        proches = difflib.get_close_matches(sound_id, list(records), n=3)
        raise KeyError(f"Unknown SFX Kit id '{sound_id}'. Closest ids: {proches or '(none)'}")
    record = dict(records[sound_id])
    racine = kit_dir or SFX_KIT_DIR
    path = os.path.join(racine, record["file"])
    if not os.path.exists(path):
        raise FileNotFoundError(f"Kit sound file missing: '{path}'")
    record["abs_path"] = path
    record["sha256_match"] = _sha256(path) == record.get("sha256")
    return record


def search_sounds(query: str, category=None, limit=5, kit_dir=None):
    """Ranks kit sounds against a free-text moment/query, best first.

    Scoring (case-insensitive): exact id hit > id substring > name substring >
    per-token hits in tags > use_for > description. avoid_for is not penalised
    (its wording varies); callers judge from use_for/avoid_for. Returns
    ``[(score, record)]`` with ``abs_path`` added to each record.
    """
    kit = load_kit(kit_dir)
    q = query.strip().lower()
    tokens = re.findall(r"[a-z0-9]+", q)
    scored = []
    for s in kit["sounds"]:
        if category and s.get("category") != category:
            continue
        hay_id = s["id"].lower()
        hay_name = s.get("name", "").lower()
        hay_tags = " ".join(s.get("tags", [])).lower()
        hay_use = " ".join(s.get("use_for", [])).lower()
        hay_desc = s.get("description", "").lower()
        score = 0
        if q == hay_id:
            score += 100
        elif q and q in hay_id:
            score += 40
        if q and q in hay_name:
            score += 20
        score += 8 * sum(1 for t in tokens if t in hay_tags)
        score += 6 * sum(1 for t in tokens if t in hay_use)
        score += 3 * sum(1 for t in tokens if t in hay_desc)
        if score:
            r = dict(s)
            r["abs_path"] = os.path.join(kit_dir or SFX_KIT_DIR, s["file"])
            scored.append((score, r))
    scored.sort(key=lambda t: (-t[0], t[1]["id"]))
    return scored[:limit]


def compute_placement(record: dict, moment_s=0.0, span_s=None, voiceover=None) -> dict:
    """Applies the kit's placement methodology to one sound (GUIDE.md §2-4).

    - ``start = moment − sync.at`` with the sync point (and every time)
      divided by the playback rate — works for every sync kind (instant,
      action-start, move-peak, arrival, release).
    - Rate fitting: when ``span_s`` is given and the sound carries
      ``span_seconds``, ``rate = span_seconds ÷ span_s`` clamped to
      ``adapt.rate`` (rate changes pitch along with speed).
    - A start before 0 (a build leading the first second) clips to 0 and is
      reported as ``trim_head_s`` — trim that much off the head at render
      time, or the sound starts late.
    - Ducking: ``under_voiceover_db`` wherever the body (timing.onset →
      timing.body_end, scaled by the rate) overlaps the ``voiceover`` window
      ``(v0, v1)``.
    """
    sync_at = float(record["sync"]["at"])
    rate = 1.0
    clamp_note = None
    span = record.get("span_seconds")
    if span_s and span:
        lo, hi = record.get("adapt", {}).get("rate", [1.0, 1.0])
        rate = float(span) / span_s
        if rate < lo:
            clamp_note = f"moment longer than fits_seconds: rate clamped {rate:.3f}→{lo}"
            rate = lo
        elif rate > hi:
            clamp_note = f"moment shorter than fits_seconds: rate clamped {rate:.3f}→{hi}"
            rate = hi
    sync_eff = sync_at / rate
    start = float(moment_s) - sync_eff
    trim_head_s = max(0.0, -start)
    start = max(0.0, start)
    gain_db = 0.0
    if voiceover:
        v0, v1 = voiceover
        onset = record["timing"]["onset"] / rate
        body_end = record["timing"]["body_end"] / rate
        if start + onset < v1 and start + body_end > v0:
            gain_db = float(record.get("under_voiceover_db") or 0)
    return {
        "sound_id": record["id"],
        "start_s": round(start, 3),
        "sync_at_s": round(sync_eff, 3),
        "sync_meets": record["sync"]["meets"],
        "rate": round(rate, 3),
        "trim_head_s": round(trim_head_s, 3),
        "gain_db": gain_db,
        "duck_note": "apply where the body overlaps speech" if gain_db else None,
        "clamp_note": clamp_note,
        "sync_how": record["sync"].get("how"),
    }


def kit_sidecar(record: dict, kit_dir=None) -> dict:
    """Builds the placement-metadata block exported next to a rendered SFX.

    Carries everything a consumer needs to place, adapt and credit the sound:
    sync point and kind, timing envelope, fits_seconds / span_seconds, level,
    ducking, rate bounds, layering hints, licence and the sha256 verification.
    """
    kit = load_kit(kit_dir)
    racine = kit_dir or SFX_KIT_DIR
    champ = (
        "id", "name", "category", "variant", "description", "use_for", "avoid_for",
        "tags", "duration", "channels", "sync", "parts", "timing", "span_seconds",
        "fits_seconds", "level", "under_voiceover_db", "adapt", "tuning",
        "pairs_with", "character",
    )
    return {
        "kit": {
            "name": kit.get("name"),
            "version": kit.get("version"),
            "license": kit.get("license", "CC0-1.0"),
            "credit": kit.get("credit"),
            "dir": racine,
            "file": record["file"],
        },
        "sound": {k: record.get(k) for k in champ if record.get(k) is not None},
        "sha256_verified": record.get("sha256_match"),
    }
