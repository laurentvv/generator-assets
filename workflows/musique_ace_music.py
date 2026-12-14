#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Musique Ace Music Workflow: direct text2music via ACE-Music V1 Flash
(audio.cpp ace_music family, Vulkan, q4_0 GGUF) — instrumental pieces and
songs from a style prompt.

First local generation 2026-12-14 (audio.cpp v0.9.8-mr3-acemusic): user
verdict "très bien [for] metal etc" — quality validated; genre control is
imprecise on dark subgenres (a gothic rock prompt drifted to metal), so
write the target style explicitly and lean on the genres the engine nails
(metal and adjacent). Validated recipe: seed 42, sampler/step engine
defaults (ab3, 15 intervals), ~RTF 1.6 on RX 6950 XT Vulkan (48 s wall for
30 s audio).

Output: WAV (48 kHz stereo PCM16, de-clicked) + MP3 preview, LUFS measured.
"""

import os
import re
from typing import Any, Dict, List

from core.config import DEFAULT_OUTPUT_DIR, slugifier_texte
from core.music_ai import (
    convertir_mp3,
    declick_fichier_wav,
    generer_musique_ace_music,
    mesurer_lufs,
)
from workflows.base import BaseWorkflow, WorkflowRegistry


@WorkflowRegistry.register
class MusiqueAceMusicWorkflow(BaseWorkflow):
    """Direct text2music piece (ACE-Music V1 Flash q4_0 GGUF, Vulkan)."""

    name = "musique_ace_music"
    description = ("Direct text2music music/song (ACE-Music V1 Flash GGUF, Vulkan): "
                   "style prompt → WAV + MP3 preview — quality user-validated 2026-12-14 "
                   "(strong on metal and adjacent genres; write dark subgenres explicitly, "
                   "gothic drifts to metal)")

    emoji = "🎸"

    # CLI declarations (audit §2.2): reuses the shared global flags only —
    # --prompt, --duration (hosted in sfx), --seed, --output, --output-dir,
    # --music-backend (hosted in music_bg, which also hosts --lyrics with a
    # "[Instrumental]" default), --langue (hosted in chanson). No exclusive
    # parameter: the validated recipe keeps the sampler/step engine defaults
    # (ab3, 15).
    PARAMETRES: List[dict] = []

    def run(self, params: Dict[str, Any]) -> Dict[str, Any]:
        prompt = (params.get("prompt") or "").strip()
        if not prompt:
            raise ValueError('Style expected as argument: main.py -w musique_ace_music "<style EN>"')
        seed = params.get("seed")
        seed = int(seed) if seed is not None and int(seed) >= 0 else 42
        duree = float(params.get("duration") or 0) or 30.0
        backend = params.get("music_backend") or "vulkan"
        # --lyrics is hosted by music_bg with the "[Instrumental]" default:
        # anything else (non-empty, not that sentinel) = song with vocals.
        brut_lyrics = (params.get("lyrics") or "").strip()
        lyrics = None if brut_lyrics in ("", "[Instrumental]") else brut_lyrics
        langue = params.get("langue") or "en"

        # Slug from the user-facing prompt BEFORE the singing-instruction
        # mutation below — the recipe sentence must not leak into folder names.
        nom = slugifier_texte(params.get("output") or prompt)[:60]

        if lyrics:
            # Validated songs recipe (2026-12-14 night sweep, user "musique et
            # voix ok"): supplying lyrics alone stays instrumental — the
            # caption must instruct the singing, and the lyrics carry
            # [Verse]/[Chorus] section tags (same convention as the ACE-Step
            # chanson route). Word-boundary check: a bare "sing" substring
            # would false-positive on words like "using".
            if not re.search(r"\bsing\w*\b", prompt.lower()):
                prompt = prompt.rstrip(" .") + (
                    ". Sing the supplied lyrics in order with verse and chorus sections."
                )
            self.log(f"Song mode: lyrics supplied ({langue}) — singing instruction appended", "🎤")

        dossier = params.get("output_dir") or ""
        if not dossier or dossier == DEFAULT_OUTPUT_DIR:
            # Suffix song/seed/duration in the folder name: a same-prompt
            # rerun with another seed/duration/mode must not overwrite the
            # previous piece (caught live 2026-12-14: a seed sweep overwrote
            # two validated pieces sharing the prompt slug).
            mode = "song" if lyrics else "instr"
            dossier = os.path.join("output", "musique_ace_music", f"{nom}_{mode}_s{seed}_d{int(duree)}")
        os.makedirs(dossier, exist_ok=True)

        self.log(f"ACE-Music V1 Flash generation (seed {seed}, {duree:.0f} s) — backend {backend}", "🎸")
        self.log(f'Prompt: "{prompt}"', "🎸")
        wav, backend_utilise = generer_musique_ace_music(
            description=prompt,
            chemin_sortie=os.path.join(dossier, "piece.wav"),
            duree=duree,
            graine=seed,
            backend=backend,
            lyrics=lyrics,
            langue=langue,
            log=lambda m: self.log(m, "   "),
        )
        # De-click before export (generated audio starts mid-waveform, §1.50)
        declick_fichier_wav(wav)
        mesures = mesurer_lufs(wav)
        mp3 = convertir_mp3(wav, os.path.join(dossier, "piece.mp3"))
        self.log(f"Piece ready: {mp3} ({mesures['I']:.1f} LUFS) — listen to validate", "✅")

        return {
            "wav": wav,
            "mp3": mp3,
            "lufs": mesures["I"],
            "backend": backend_utilise,
            "duree": duree,
            "seed": seed,
            "song": bool(lyrics),
            "langue": langue if lyrics else None,
            "files": [wav, mp3],
        }
