#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""In-process loudness: ITU-R BS.1770-4 meter + soft-clip mastering ladder.

The meter (integrated LUFS with EBU R128 gating, interpolated true peak) runs
on plain 48 kHz stereo float lists with zero dependencies, so pytest can
assert "the render lands within ±0.5 LU of target, TP ≤ ceiling" without
spawning ffmpeg, and the master stage can measure inside its search loop.

The mastering ladder masters to a target LUFS by trying a series of tanh
soft-clip drives: linear gain cannot make a sparse mix louder, saturation can.
If no drive reaches the target within the true-peak ceiling, the mix ships
QUIETER rather than crushed and the result is flagged sparse.

Meter ported from github.com/Nyxera0x/cutaway (MIT), sfx/loudness.py;
master ladder from sfx/mix.py ``Mix.master``. Adapted 2026-12-31 (/pepites)
from a mixer class to plain stereo lists. Note: the repo's ffmpeg loudnorm
convention stays TP ≤ −3 dBTP; the default ceiling here is −2.0 dB to leave
room for AAC overshoot in muxed MP4 (same rationale as the source).
"""

import math
from typing import Dict, List, Optional, Sequence, Tuple

# K-weighting at 48 kHz: high shelf, then high-pass (coefficients from BS.1770).
_SHELF = ((1.53512485958697, -2.69169618940638, 1.19839281085285), (-1.69065929318241, 0.73248077421585))
_HIGHPASS = ((1.0, -2.0, 1.0), (-1.99004745483398, 0.99007225036621))
DRIVES = (1.2, 1.5, 1.8, 2.0, 2.2, 2.5, 3.0, 4.0)


def _biquad(x: Sequence[float], coeffs) -> List[float]:
    (b0, b1, b2), (a1, a2) = coeffs
    y = [0.0] * len(x)
    x1 = x2 = y1 = y2 = 0.0
    for i, xi in enumerate(x):
        yi = b0 * xi + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, xi, y1, yi
        y[i] = yi
    return y


def _kernels(taps: int = 8):
    out = []
    for frac in (0.25, 0.5, 0.75):
        k = []
        for j in range(-taps + 1, taps + 1):
            d = j - frac
            k.append((j, math.sin(math.pi * d) / (math.pi * d) * 0.5 * (1 + math.cos(math.pi * d / taps))))
        out.append(k)
    return out


_TP_KERNELS = _kernels()


def true_peak(x: Sequence[float], near: float = 0.7) -> float:
    """Linear true peak: 4x windowed-sinc interpolation around samples above near × sample peak."""
    peak = max(map(abs, x)) or 0.0
    lim = near * peak
    tp = peak
    for i in range(8, len(x) - 8):
        if abs(x[i]) < lim and abs(x[i + 1]) < lim:
            continue
        for kernel in _TP_KERNELS:
            v = abs(sum(c * x[i + j] for j, c in kernel))
            if v > tp:
                tp = v
    return tp


def integrated_lufs(left: Sequence[float], right: Sequence[float], sr: int = 48000) -> float:
    """Integrated loudness in LUFS; -inf for silence."""
    if sr != 48000:
        raise ValueError("K-weighting coefficients here are for 48 kHz")
    kl = _biquad(_biquad(left, _SHELF), _HIGHPASS)
    kr = _biquad(_biquad(right, _SHELF), _HIGHPASS)

    cs = [0.0]
    acc = 0.0
    for a, b in zip(kl, kr):
        acc += a * a + b * b
        cs.append(acc)

    block, hop = int(0.4 * sr), int(0.1 * sr)
    z = [(cs[i + block] - cs[i]) / block for i in range(0, len(kl) - block + 1, hop)]

    def lufs(power):
        return -0.691 + 10 * math.log10(power)

    above_abs = [p for p in z if p > 0 and lufs(p) > -70]
    if not above_abs:
        return float("-inf")
    relative = lufs(sum(above_abs) / len(above_abs)) - 10
    gated = [p for p in above_abs if lufs(p) > relative]
    return lufs(sum(gated) / len(gated))


def measure(left: Sequence[float], right: Sequence[float], sr: int = 48000) -> Dict[str, float]:
    """Meter reading: integrated LUFS, sample peak dB and true peak dB."""
    lufs = integrated_lufs(left, right, sr)
    peak = max(max(map(abs, left)), max(map(abs, right))) or 0.0
    tp = max(true_peak(left), true_peak(right)) if peak else 0.0
    return {
        "lufs": lufs,
        "peak_db": 20 * math.log10(peak) if peak else float("-inf"),
        "true_peak_db": 20 * math.log10(tp) if tp else float("-inf"),
    }


def master(
    left: Sequence[float],
    right: Sequence[float],
    target_lufs: float = -14.0,
    ceiling_db: float = -2.0,
    fade_out: float = 0.25,
    sr: int = 48000,
    drives: Sequence[float] = DRIVES,
) -> Tuple[List[float], List[float], Dict[str, object]]:
    """Soft-clip and gain so the mix hits target_lufs with true peak ≤ ceiling.

    Drive only rises when the ceiling would otherwise be crossed. If no drive
    reaches the target within the ceiling the mix comes out quieter rather
    than crushed and ``info["sparse"]`` names the cure. Returns
    ``(left, right, info)`` with measured ``lufs`` / ``peak_db`` / ``drive``.
    """
    n = len(left)
    peak = max(max(map(abs, left)), max(map(abs, right))) or 1.0
    ceiling = 10 ** (ceiling_db / 20)
    fade_n = int(fade_out * sr) if fade_out else 0
    fade = [1.0] * n
    if fade_n and n > fade_n:
        fade = [1.0 if i < n - fade_n else (n - i) / fade_n for i in range(n)]

    def driven(drive: float) -> Tuple[List[float], List[float]]:
        norm = math.tanh(drive)
        return (
            [math.tanh(drive * x / peak) / norm * f for x, f in zip(left, fade)],
            [math.tanh(drive * x / peak) / norm * f for x, f in zip(right, fade)],
        )

    best: Optional[Tuple[float, float, List[float], List[float], float, float]] = None
    for drive in drives:
        dl, dr = driven(drive)
        gain = 10 ** ((target_lufs - integrated_lufs(dl, dr, sr)) / 20)
        if gain > ceiling:
            continue
        tp = max(true_peak(dl), true_peak(dr))
        fit = min(gain, ceiling / tp)
        if best is None or fit / gain > best[0]:
            best = (fit / gain, drive, dl, dr, fit, tp)
        if gain * tp <= ceiling:
            break
    sparse = False
    if best is None:
        sparse = True
        drive = drives[0]
        dl, dr = driven(drive)
        tp = max(true_peak(dl), true_peak(dr))
        gain = ceiling / tp
    else:
        _, drive, dl, dr, gain, tp = best

    out_l = [x * gain for x in dl]
    out_r = [x * gain for x in dr]
    lufs = integrated_lufs(out_l, out_r, sr)
    info: Dict[str, object] = {
        "lufs": lufs,
        "peak_db": 20 * math.log10(gain * tp) if tp else float("-inf"),
        "drive": drive,
        "sparse": sparse,
    }
    if lufs < target_lufs - 0.5:
        info["sparse"] = True
        info["note"] = (
            f"{lufs:.1f} LUFS, short of {target_lufs}: the mix is too sparse to get louder "
            "without clipping. Add sustained sound (a pad, longer tails) or accept it quieter."
        )
    return out_l, out_r, info
