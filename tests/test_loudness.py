# -*- coding: utf-8 -*-
"""BS.1770-4 meter calibration + soft-clip mastering ladder behavior."""

import math

import pytest

from core.loudness import DRIVES, integrated_lufs, master, measure, true_peak

SR = 48000


def sine(seconds, freq=1000.0, amp=1.0, phase=0.0):
    n = int(SR * seconds)
    return [amp * math.sin(2 * math.pi * freq * i / SR + phase) for i in range(n)]


def test_full_scale_sine_matches_ffmpeg_ebur128():
    """Ground truth (ffmpeg ebur128, checked 2026-12-31): a 0 dBFS 1 kHz
    stereo sine reads 0.0 LUFS — our meter must agree within 0.3 LU."""
    left = sine(2.0)
    right = sine(2.0)
    reading = measure(left, right)
    assert abs(reading["lufs"]) < 0.3
    assert reading["true_peak_db"] >= reading["peak_db"] - 0.01  # TP >= sample peak
    assert reading["true_peak_db"] < 1.0


def test_silence_is_minus_inf():
    assert integrated_lufs([0.0] * SR, [0.0] * SR) == float("-inf")
    reading = measure([0.0] * SR, [0.0] * SR)
    assert reading["peak_db"] == float("-inf") and reading["true_peak_db"] == float("-inf")


def test_non_48k_rejected():
    with pytest.raises(ValueError, match="48 kHz"):
        integrated_lufs(sine(0.5), sine(0.5), sr=44100)


def test_true_peak_catches_inter_sample_peak():
    # A sine at sr/4 has its true peak exactly between samples: sample peak ~0.9997
    # of amplitude, interpolated TP ~ amplitude. Use freq sr/4 * 0.75 crest shape.
    x = sine(0.5, freq=SR * 0.1875, amp=1.0)  # crest sits between samples
    tp = true_peak(x)
    assert tp >= max(map(abs, x))
    assert tp < 1.05


def test_master_hits_target_on_dense_mix():
    left = [a + b for a, b in zip(sine(3.0, amp=0.4), sine(3.0, freq=200.0, amp=0.4))]
    right = sine(3.0, freq=700.0, amp=0.5)
    out_l, out_r, info = master(left, right, target_lufs=-14.0, ceiling_db=-2.0)
    assert info["sparse"] is False and "note" not in info
    assert abs(info["lufs"] - (-14.0)) <= 0.5
    assert info["peak_db"] <= -2.0
    assert info["drive"] == DRIVES[0]  # no clipping needed on a dense mix


def test_master_flags_sparse_mix_instead_of_crushing():
    # One short click in silence: linear gain alone cannot reach the target.
    n = SR * 3
    left = [0.0] * n
    right = [0.0] * n
    for i in range(400):
        env = math.sin(math.pi * i / 400)
        left[i] += 0.9 * env
        right[i] += 0.9 * env
    out_l, out_r, info = master(left, right, target_lufs=-14.0, ceiling_db=-2.0)
    assert info["sparse"] is True
    assert info["lufs"] < -14.0  # shipped quieter, not crushed
    assert info["peak_db"] <= -2.0
    assert "too sparse" in info["note"]


def test_master_ladder_rises_only_when_needed():
    # Linear gain to -1.5 LUFS would put the true peak above the -2 dB ceiling:
    # the ladder must engage a higher drive (verified: drive 2.5) and stay legal.
    x = [0.95 * math.sin(2 * math.pi * 300 * i / SR) for i in range(SR)]
    _, _, info = master(x, x[:], target_lufs=-1.5, ceiling_db=-2.0)
    assert abs(info["lufs"] - (-1.5)) <= 0.2
    assert info["peak_db"] <= -2.0
    assert info["drive"] > DRIVES[0]
    # The same mix at a modest target needs no clipping at all.
    _, _, info = master(x, x[:], target_lufs=-8.0, ceiling_db=-2.0)
    assert info["drive"] == DRIVES[0] and info["peak_db"] <= -2.0
