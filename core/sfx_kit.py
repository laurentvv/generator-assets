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

import numpy as np

from core.music_ai import charger_audio, ressampler

# Env override, same pattern as the web-assets DB path in core/config.py.
SFX_KIT_DIR = os.getenv("SFX_KIT_DIR", os.path.join("C:\\Modeles_LLM", "sfx-kit-wyzowl"))

_KIT_CACHE = {}

# The kit files start and end on silence; only a cut into the sound body
# needs a fade to avoid a click (kit guide: 10-30 ms on a trimmed start).
FADE_TRIM_S = 0.015
# Track peak ceiling (same convention as the sfx workflow, 0.9 float peak).
PIC_CIBLE_PISTE = 0.9
SR_PISTE = 44100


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


def _charger_mono(abs_path: str, sr: int = SR_PISTE) -> np.ndarray:
    """Loads an audio file as mono float64 at the track's sample rate."""
    audio, sr_in = charger_audio(abs_path)
    audio, _ = ressampler(audio, sr_in, sr)
    return audio.mean(axis=1) if audio.ndim > 1 else audio.astype(np.float64)


def _apply_rate(mono: np.ndarray, rate: float) -> np.ndarray:
    """Changes the playback rate by resampling (the kit's own model: pitch
    moves with speed, and every time divides by the rate)."""
    if rate == 1.0 or len(mono) == 0:
        return mono
    nouvelle_longueur = max(1, int(round(len(mono) / rate)))
    idx = np.linspace(0.0, len(mono) - 1, nouvelle_longueur)
    return np.interp(idx, np.arange(len(mono)), mono)


def resoudre_evenement(event: dict, kit_dir=None) -> tuple:
    """Resolves one track event to a verified kit record.

    ``sound`` (exact kit id) or ``search`` (free text, top hit, optional
    ``category`` filter) — the resolved record always comes from get_sound
    (abs_path + sha256 verified).
    """
    if event.get("sound"):
        return get_sound(event["sound"], kit_dir)
    if event.get("search"):
        hits = search_sounds(event["search"], category=event.get("category"), limit=1, kit_dir=kit_dir)
        if not hits:
            raise ValueError(f"No SFX Kit sound matches search '{event['search']}'")
        return get_sound(hits[0][1]["id"], kit_dir)
    raise ValueError("Track event needs 'sound' (exact kit id) or 'search' (free-text query).")


def render_track(events, sr=SR_PISTE, voiceover=None, total_s=None, kit_dir=None) -> dict:
    """Renders a multi-event SFX track from kit sounds (mono mixdown).

    Each event: ``sound`` (kit id) or ``search`` (+ optional ``category``),
    ``moment`` (seconds on the timeline), optional ``span`` (fits the moment
    via rate), optional ``gain_db`` (extra gain on top of the ducking).
    Every sound is placed with compute_placement (start = moment − sync.at,
    ducking at the voiceover overlap), the rate is applied by resampling,
    a trimmed head gets FADE_TRIM_S of fade-in, and the final peak is kept
    ≤ PIC_CIBLE_PISTE with a uniform safety gain (relative kit levels
    preserved). Returns audio (float64 mono), sr, placements, safety_gain_db
    and total_s.
    """
    resolus = []
    for i, event in enumerate(events):
        record = resoudre_evenement(event, kit_dir)
        placement = compute_placement(
            record, moment_s=event.get("moment", 0.0), span_s=event.get("span"), voiceover=voiceover
        )
        resolus.append((record, placement, float(event.get("gain_db") or 0.0)))

    if total_s is None:
        fins = [p["start_s"] + r["duration"] / p["rate"] for r, p, _ in resolus]
        if voiceover:
            fins.append(voiceover[1])
        total_s = round(max(fins, default=1.0) + 0.5, 3)
    total_s = float(total_s)
    tampon = np.zeros(int(round(total_s * sr)), dtype=np.float64)

    placements = []
    for record, placement, extra in resolus:
        audio = _apply_rate(_charger_mono(record["abs_path"], sr), placement["rate"])
        if placement["trim_head_s"] > 0:
            coupe = int(round(placement["trim_head_s"] * sr))
            audio = audio[min(coupe, len(audio)):]
            fondu = int(round(FADE_TRIM_S * sr))
            if fondu > 0 and len(audio) > fondu:
                audio = audio.copy()
                audio[:fondu] *= np.linspace(0.0, 1.0, fondu)
        gain = 10.0 ** ((placement["gain_db"] + extra) / 20.0)
        i0 = int(round(placement["start_s"] * sr))
        if i0 < len(tampon):
            i1 = min(len(tampon), i0 + len(audio))
            tampon[i0:i1] += audio[: i1 - i0] * gain
        placements.append(dict(placement, extra_gain_db=extra, clipped=bool(i0 + len(audio) > len(tampon))))

    pic = float(np.max(np.abs(tampon))) if tampon.size else 0.0
    safety_gain_db = 0.0
    if pic > PIC_CIBLE_PISTE:
        safety_gain_db = round(20.0 * np.log10(PIC_CIBLE_PISTE / pic), 2)
        tampon *= 10.0 ** (safety_gain_db / 20.0)
    return {
        "audio": tampon,
        "sr": sr,
        "placements": placements,
        "safety_gain_db": safety_gain_db,
        "total_s": total_s,
    }
