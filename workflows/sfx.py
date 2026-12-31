#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SFX Workflow: generation of sound effects and SFX for game assets (Godot 4).
Produces:
- WAV audio file (PCM 16-bit)
- OGG Vorbis audio file (Godot-optimized Stream)

Engines (param `sfx_engine`):
- `ia` (default): Stable Audio 3 Small SFX via audio.cpp — user-validated on
  2026-09-09 (4/5 "ok", peak normalization integrated after the "low volume"
  rejection of the rain sample). Any descriptive EN prompt is possible.
- `procedural`: historical numpy synthesis (frozen types: sword, coin, explosion…).
- `kit`: Wyzowl SFX Kit (core/sfx_kit.py) — 320 curated CC0 sounds
  (48 kHz/24-bit, loudness-matched, sha256-verified) resolved by id
  (--sfx-kit-id) or searched from the prompt; exports a .kit.json sidecar
  with the kit's placement metadata (sync point, ducking, rate bounds).
"""

import os
from typing import Any, Dict
import numpy as np

from core.audio_ops import exporter_sfx_godot, synthetiser_sfx
from core.config import DEFAULT_OUTPUT_DIR, slugifier_texte
from core.music_ai import charger_audio, normaliser_pic, ressampler
from core.sfx_ia import generer_sfx_ia
from core.web_assets import resoudre_reference_web_assets
from workflows.base import BaseWorkflow, WorkflowRegistry


@WorkflowRegistry.register
class SFXWorkflow(BaseWorkflow):
    """Generation of sound effects and SFX for Godot 4."""

    name = "sfx"
    description = "Video game sound effects & SFX (.wav / .ogg) — AI engine (SA3 small SFX), procedural synthesis or curated CC0 SFX Kit"

    emoji = "🔊"

    # CLI declarations (audit §2.2, migration from cli/parser.py's flat table:
    # help/defaults kept as-is, unchanged surface). --duration serves the whole
    # audio family (sfx, audio_ambience, music_bg, chanson, musique_adn/essence):
    # it lives here, first user workflow of the family in the registry.
    PARAMETRES = [
        dict(flags=("--duration",), type=float, default=None,
             help="Duration in seconds (sfx, sfx_track, audio_ambience, music_bg, chanson, musique_adn/essence; default: workflow-specific — 1.5 sfx, auto sfx_track, 8.0 ambience, 12.0 music_bg, 180.0 chanson, 60.0 musique_adn, 30.0 musique_essence)."),
        dict(flags=("--sfx-engine",), dest="sfx_engine", choices=["ia", "procedural", "kit"], default="ia",
             help="Engine of the sfx workflow: ia = Stable Audio 3 Small SFX via audio.cpp (validated 2026-09-09, peak normalization included, free EN prompt) | procedural = numpy synthesis (frozen types sword/coin/explosion…) | kit = Wyzowl SFX Kit curated CC0 library (instant, deterministic, loudness-matched; placement sidecar exported)."),
        dict(flags=("--sfx-kit-id",), dest="sfx_kit_id", default=None,
             help="Exact sound id from the Wyzowl SFX Kit (engine kit), e.g. data-countup-medium. Without it, --prompt is used as a free-text search over the kit's use_for/tags."),
    ]

    def run(self, params: Dict[str, Any]) -> Dict[str, Any]:
        ref_lib = (params.get("ref_lib") or "").strip()
        prompt = params.get("prompt") or (ref_lib if ref_lib else "sword_slash")
        output_dir = params.get("output_dir", DEFAULT_OUTPUT_DIR)
        duree = float(params.get("duration", 1.5))
        graine = int(params.get("seed", 42))
        engine = params.get("sfx_engine") or "ia"
        nom_base = params.get("output") or f"{slugifier_texte(prompt)}_sfx"

        os.makedirs(output_dir, exist_ok=True)
        lib_hit = None
        kit_record = None

        if ref_lib:
            from scripts.generer_depuis_reference import convertir_en_wav

            lib_hit = resoudre_reference_web_assets(
                ref_lib, asset_type="audio", max_duration_ms=30000
            )
            self.log(
                f"Curated SFX resolved from web-assets: {lib_hit['rel_path']} "
                f"({lib_hit['licence']['licence']})"
            )
            wav_src = convertir_en_wav(lib_hit["abs_path"])
            try:
                audio_raw, sr_in = charger_audio(wav_src)
            finally:
                if wav_src != lib_hit["abs_path"] and os.path.exists(wav_src):
                    os.remove(wav_src)
            audio_res, sr = ressampler(audio_raw, sr_in, 44100)
            audio_data = normaliser_pic(audio_res, pic_dbfs=-1.0)
            duree = round(len(audio_data) / float(sr), 3)
            engine = "web_assets"
        elif engine == "kit":
            from core.sfx_kit import get_sound, kit_sidecar, search_sounds

            kit_record = None
            if params.get("sfx_kit_id"):
                kit_record = get_sound(params["sfx_kit_id"])
                self.log(f"SFX Kit sound '{kit_record['id']}' ({kit_record['category']}, level {kit_record['level']['lufs']} LUFS at 0 dB) resolved by id.")
            else:
                hits = search_sounds(prompt, limit=5)
                if not hits:
                    raise ValueError(
                        f"No SFX Kit sound matches '{prompt}' — pass --sfx-kit-id "
                        "(browse sounds/<category>/ or the kit's catalogue.md)."
                    )
                kit_record = hits[0][1]
                kit_record = get_sound(kit_record["id"])  # verified record (abs_path + sha256)
                alts = ", ".join(f"{r['id']} ({score})" for score, r in hits[1:])
                self.log(f"SFX Kit search '{prompt}' → '{kit_record['id']}' ({kit_record['category']})" + (f"; alternatives: {alts}" if alts else ""))
            if not kit_record["sha256_match"]:
                self.log("WARNING: kit file sha256 mismatch vs sounds.json (stale vendored copy — re-download the kit).", emoji="⚠️")
            self.log(f"Kit sound: {kit_record['description']} [use for: {'; '.join(kit_record.get('use_for', [])[:2])}]")
            self.log("Kit engine: the duration comes from the sound itself (--duration ignored).")
            audio_raw, sr_in = charger_audio(kit_record["abs_path"])
            audio_res, sr = ressampler(audio_raw, sr_in, 44100)
            audio_data = normaliser_pic(audio_res, pic_dbfs=-1.0)
            duree = round(len(audio_data) / float(sr), 3)
        elif engine == "ia":
            self.log(f"AI synthesis (SA3 small SFX, seed {graine}) for '{prompt}' (Duration: {duree:.1f}s, 44.1kHz stereo)...")
            res = generer_sfx_ia(prompt, duree=duree, seed=graine)
            audio_data, sr = res["audio"], res["sr"]
            if res["niveau_mode"] == "nappe":
                self.log(f"Pad detected ({res['lufs_source']:.1f} LUFS): +{res['gain_db']} dB toward −16 LUFS (peaks capped), texture intact.")
            else:
                self.log(f"Generation OK (RTF {res['rtf']:.2f}, source peak {20 * np.log10(max(res['pic_source'], 1e-9)):.1f} dBFS → normalized).")
            if res["rognage_pct"] > 0.01:
                self.log(f"Lead-in/lead-out silences trimmed: −{res['rognage_pct']} % of duration.")
        else:
            self.log(f"Procedural synthesis of the sound effect for '{prompt}' (Duration: {duree:.1f}s, 44.1kHz)...")
            audio_data, sr = synthetiser_sfx(sfx_type=prompt, duree=duree, sr=44100), 44100

        self.log("Exporting the Godot 4 audio formats (.wav, .ogg)...")
        chemin_wav, chemin_ogg = exporter_sfx_godot(nom_base, output_dir, audio_data, sr)

        chemin_sidecar = None
        if engine == "kit":
            # The kit's placement metadata rides with the export: place the
            # sound at (moment − sync.at), duck it by under_voiceover_db
            # under speech, fit rates via adapt.rate — no need for the guide.
            import json

            from core.sfx_kit import kit_sidecar as construire_sidecar

            chemin_sidecar = os.path.splitext(chemin_wav)[0] + ".kit.json"
            with open(chemin_sidecar, "w", encoding="utf-8") as f:
                json.dump(construire_sidecar(kit_record), f, indent=2, ensure_ascii=False)
            sync = kit_record["sync"]
            self.log(
                f"Placement sidecar: {chemin_sidecar} "
                f"(sync.at {sync['at']} s → meets {sync['meets']}; "
                f"duck {kit_record.get('under_voiceover_db') or 0} dB under voiceover; "
                f"rate bounds {kit_record.get('adapt', {}).get('rate', [1, 1])})."
            )

        self.log(f"Sound effect exported successfully to '{output_dir}/':", emoji="🎉")
        self.log(f"  • WAV format: {chemin_wav} (PCM 16-bit)")
        self.log(f"  • OGG format: {chemin_ogg} (AudioStreamPlayer Godot)", emoji="💎")

        return {
            "wav": chemin_wav,
            "ogg": chemin_ogg,
            "duration": duree,
            "engine": engine,
            "ref_lib_asset": lib_hit["rel_path"] if lib_hit else None,
            "kit_id": kit_record["id"] if kit_record else None,
            "sidecar": chemin_sidecar,
            "files": [chemin_wav, chemin_ogg]
        }
