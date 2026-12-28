#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression guards for audio bed trailing silence, LUFS target, and true peak (audit A13/A15)."""

import numpy as np
import soundfile as sf


def _make_sine_with_trailing_silence(sr: int = 48000, tone_s: float = 4.0, silence_s: float = 5.0) -> np.ndarray:
    t = np.linspace(0.0, tone_s, int(sr * tone_s), endpoint=False, dtype=np.float32)
    tone = 0.25 * np.sin(2.0 * np.pi * 440.0 * t)
    stereo = np.stack([tone, tone], axis=1)
    silence = np.zeros((int(sr * silence_s), 2), dtype=np.float32)
    return np.concatenate([stereo, silence], axis=0)


def test_detect_and_trim_trailing_silence():
    from core.music_ai import detecter_silence_final, trim_trailing_silence

    sr = 48000
    audio = _make_sine_with_trailing_silence(sr=sr, tone_s=4.0, silence_s=5.0)
    tail_s = detecter_silence_final(audio, sr)
    assert tail_s >= 4.5, f"Expected >= 4.5 s trailing silence, got {tail_s}"

    trimmed, removed_s = trim_trailing_silence(audio, sr)
    assert removed_s >= 4.0
    assert detecter_silence_final(trimmed, sr) <= 0.5


def test_exporter_bed_lufs_trims_dead_tail_and_hits_target(tmp_path):
    from core.music_ai import charger_audio, detecter_silence_final, exporter_bed_lufs

    sr = 48000
    src = tmp_path / "src_with_tail.wav"
    dst = tmp_path / "bed_out.wav"
    sf.write(str(src), _make_sine_with_trailing_silence(sr=sr, tone_s=4.0, silence_s=5.0), sr, subtype="PCM_16")

    mesures = exporter_bed_lufs(str(src), str(dst), lufs_cible=-30.0)
    assert dst.is_file()
    assert abs(mesures["I"] - (-30.0)) <= 2.5, f"Bed LUFS drifted from -30.0: {mesures['I']}"
    assert mesures["TP"] <= -0.9, f"Bed true peak exceeded -0.9 dBTP: {mesures['TP']}"

    out_audio, out_sr = charger_audio(str(dst))
    assert detecter_silence_final(out_audio, out_sr) <= 1.0, (
        "Dead trailing silence survived exporter_bed_lufs"
    )
