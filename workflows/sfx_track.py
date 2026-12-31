#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SFX Track workflow: multi-event sound-effect track built from the Wyzowl
SFX Kit (CC0, core/sfx_kit.py).

Renders ONE mono 44.1 kHz track where every kit sound is placed with the
kit's own methodology (start = moment − sync.at, rate fit to the moment's
length, under_voiceover_db ducking where the sound's body overlaps the
voiceover window) — the programmatic complement of the kit GUIDE's worked
example. A trimmed head (event placed before t=0) gets a 15 ms fade-in;
the final peak is kept ≤ 0.9 with a uniform safety gain (relative kit
levels preserved).

Outputs:
- WAV (PCM 16-bit) + OGG Vorbis (same export path as the sfx workflow)
- .kit_track.json sidecar: events, per-event placement, voiceover window,
  safety gain, kit version/licence — everything needed to re-render or audit.

Consumers: ai-doc2video (SFX beds under voiceover for montoplan videos),
Godot (cutscene stingers), any project needing placed sound design.
"""

import json
import math
import os
from typing import Any, Dict

from core.audio_ops import exporter_sfx_godot
from core.config import DEFAULT_OUTPUT_DIR
from core.music_ai import charger_audio, ressampler
from core.sfx_kit import load_kit, render_track
from workflows.base import BaseWorkflow, WorkflowRegistry


def analyser_fenetre(spec: str):
    """Parses a "0.5-5.0" voiceover window into (start, end) seconds."""
    parties = str(spec).replace(" ", "").split("-")
    if len(parties) != 2:
        raise ValueError(f"--voiceover expects 'start-end' in seconds, got '{spec}'")
    v0, v1 = float(parties[0]), float(parties[1])
    if not (0.0 <= v0 < v1):
        raise ValueError(f"--voiceover window invalid (need 0 ≤ start < end), got '{spec}'")
    return (v0, v1)


def charger_evenements(spec: str):
    """Loads the event list from a JSON file path or an inline JSON string."""
    brut = spec
    if os.path.exists(spec):
        with open(spec, encoding="utf-8") as f:
            brut = f.read()
    events = json.loads(brut)
    if not isinstance(events, list) or not events:
        raise ValueError("--events must be a non-empty JSON list of events")
    return events


@WorkflowRegistry.register
class SFXTrackWorkflow(BaseWorkflow):
    """Multi-event SFX track from the Wyzowl SFX Kit (placement methodology)."""

    name = "sfx_track"
    description = "Multi-event SFX track from the Wyzowl SFX Kit (sync-point placement, voiceover ducking, rate fitting)"

    emoji = "🎛️"

    PARAMETRES = [
        dict(flags=("--events",), dest="events", default=None,
             help="SFX Track: JSON file path or inline JSON list of events. Event: {\"sound\": <kit id> | \"search\": <query>, \"moment\": <seconds>, \"span\": <optional seconds>, \"gain_db\": <optional extra dB>, \"category\": <optional search filter>}."),
        dict(flags=("--voiceover",), dest="voiceover", default=None,
             help="SFX Track: voiceover window 'start-end' in seconds (e.g. '0.5-5.0'); kit sounds are ducked by their under_voiceover_db where they overlap it."),
        dict(flags=("--voix-file",), dest="voix_file", default=None,
             help="SFX Track: optional voiceover audio file mixed into the track as-is (from t=0; the SFX stay ducked relative to the window)."),
    ]

    def run(self, params: Dict[str, Any]) -> Dict[str, Any]:
        if not params.get("events"):
            raise ValueError("sfx_track requires --events (JSON file path or inline JSON list of events)")
        events = charger_evenements(params["events"])
        voiceover = analyser_fenetre(params["voiceover"]) if params.get("voiceover") else None
        output_dir = params.get("output_dir", DEFAULT_OUTPUT_DIR)
        nom_base = params.get("output") or "sfx_track"
        total_s = params.get("duration")  # global --duration flag (declared on sfx)

        kit = load_kit()
        self.log(f"Rendering {len(events)} kit event(s) — window {voiceover or 'none'}, total {total_s or 'auto'} s...")

        res = render_track(events, voiceover=voiceover, total_s=total_s)

        for i, (event, placement) in enumerate(zip(events, res["placements"]), 1):
            label = placement["sound_id"]
            bits = [f"@ {placement['start_s']} s", f"rate {placement['rate']}", f"meets {placement['sync_meets']}"]
            if placement["gain_db"]:
                bits.append(f"duck {placement['gain_db']} dB")
            if placement.get("extra_gain_db"):
                bits.append(f"+{placement['extra_gain_db']} dB")
            if placement["trim_head_s"]:
                bits.append(f"head trim {placement['trim_head_s']} s (fade-in)")
            if placement.get("clamp_note"):
                bits.append(placement["clamp_note"])
            if placement.get("clipped"):
                bits.append("WARNING: tail clipped by total duration")
            self.log(f"  {i}. {label} " + " · ".join(bits))
        if res["safety_gain_db"]:
            self.log(f"Peak safety: uniform {res['safety_gain_db']} dB (track peak > −0.9 dBFS; kit relative levels preserved).")

        if params.get("voix_file"):
            voix, sr_v = charger_audio(params["voix_file"])
            voix, _ = ressampler(voix, sr_v, res["sr"])
            mono = voix.mean(axis=1) if voix.ndim > 1 else voix
            n = min(len(mono), len(res["audio"]))
            res["audio"][:n] += mono[:n]
            pic = float(max(abs(res["audio"]).max(), 1e-9))
            if pic > 0.9:
                res["audio"] *= 0.9 / pic
                self.log(f"Voiceover mixed in; uniform −{20 * math.log10(pic / 0.9):.2f} dB peak guard applied.")
            res["total_s"] = round(max(res["total_s"], len(mono) / res["sr"]), 3)

        audio_data = res["audio"].astype("float32")
        chemin_wav, chemin_ogg = exporter_sfx_godot(nom_base, output_dir, audio_data, res["sr"])

        # Sidecar: events + placements + window + kit provenance (audit/re-render).
        sidecar = {
            "kit": {
                "name": kit.get("name"),
                "version": kit.get("version"),
                "license": kit.get("license", "CC0-1.0"),
                "credit": kit.get("credit"),
            },
            "voiceover_s": list(voiceover) if voiceover else None,
            "total_s": res["total_s"],
            "safety_gain_db": res["safety_gain_db"],
            "voix_file": params.get("voix_file"),
            "events": [
                {**ev, "placement": pl} for ev, pl in zip(events, res["placements"])
            ],
        }
        chemin_sidecar = os.path.join(output_dir, f"{nom_base}.kit_track.json")
        with open(chemin_sidecar, "w", encoding="utf-8") as f:
            json.dump(sidecar, f, indent=2, ensure_ascii=False)

        self.log(f"SFX track exported successfully to '{output_dir}/':", emoji="🎉")
        self.log(f"  • WAV: {chemin_wav} · OGG: {chemin_ogg} · {res['total_s']} s, {len(events)} event(s)")
        self.log(f"  • Sidecar: {chemin_sidecar}", emoji="📝")

        return {
            "wav": chemin_wav,
            "ogg": chemin_ogg,
            "sidecar": chemin_sidecar,
            "duration": res["total_s"],
            "events": len(events),
            "safety_gain_db": res["safety_gain_db"],
            "engine": "sfx_kit",
            "files": [chemin_wav, chemin_ogg, chemin_sidecar],
        }
