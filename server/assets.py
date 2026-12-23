"""Output library: incremental indexer, thumbnails, audio waveforms, MIME map.

The factory writes to output/ without a central manifest; the UI discovers
artifacts by walking output/ (skipping the _webui runtime dir) and
godot_assets/ (validated inputs), keeping the result in the outputs table.
Walks run in a threadpool and are throttled (30 s).
"""

import asyncio
import hashlib
import logging
import os
import time
import wave
from pathlib import Path
from typing import Dict, Optional

import numpy as np
from PIL import Image, ImageDraw

from server import db, paths

logger = logging.getLogger(__name__)

# kind -> extensions (lowercase, no dot)
EXTENSIONS: Dict[str, set] = {
    "image": {"png", "jpg", "jpeg", "webp", "gif", "bmp", "tga"},
    "video": {"webm", "mp4", "mkv", "mov", "avi"},
    "audio": {"wav", "mp3", "ogg", "oga", "flac", "m4a", "opus"},
    "model": {"glb", "gltf", "ply", "obj", "fbx", "blend"},
    "doc": {"md", "txt", "json", "tres", "tscn", "gdshader", "gd", "csv", "log"},
}

MIME: Dict[str, str] = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
    "gif": "image/gif", "bmp": "image/bmp", "tga": "image/x-tga",
    "webm": "video/webm", "mp4": "video/mp4", "mkv": "video/x-matroska",
    "mov": "video/quicktime", "avi": "video/x-msvideo",
    "wav": "audio/wav", "mp3": "audio/mpeg", "ogg": "audio/ogg", "oga": "audio/ogg",
    "flac": "audio/flac", "m4a": "audio/mp4", "opus": "audio/opus",
    "glb": "model/gltf-binary", "gltf": "model/gltf+json", "ply": "application/octet-stream",
    "json": "application/json", "md": "text/markdown; charset=utf-8",
    "txt": "text/plain; charset=utf-8", "log": "text/plain; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
    "tres": "text/plain; charset=utf-8", "tscn": "text/plain; charset=utf-8",
    "gdshader": "text/plain; charset=utf-8", "gd": "text/plain; charset=utf-8",
}


def classify(path: Path) -> Optional[str]:
    ext = path.suffix.lower().lstrip(".")
    for kind, exts in EXTENSIONS.items():
        if ext in exts:
            return kind
    return None


def mime_for(path: Path) -> str:
    return MIME.get(path.suffix.lower().lstrip("."), "application/octet-stream")


_last_refresh = 0.0
_refresh_lock = asyncio.Lock()
_pregen_task: Optional[asyncio.Task] = None


async def refresh(force: bool = False) -> None:
    """(Re)index the allowed roots; throttled to one walk per 30 s.

    The walk itself is fast (batched transaction + pruned traversal). The
    thumbnail/waveform backlog is drained by a fire-and-forget task so page
    renders never wait on media generation — templates read cache-only.
    The task spawn happens under the same lock (no duplicate drainers).
    """
    global _last_refresh, _pregen_task
    if not force and time.time() - _last_refresh < 30:
        return
    async with _refresh_lock:
        if not force and time.time() - _last_refresh < 30:
            return
        await asyncio.to_thread(_walk_and_upsert)
        _last_refresh = time.time()
        if _pregen_task is None or _pregen_task.done():
            _pregen_task = asyncio.create_task(asyncio.to_thread(pregen_background))


def _walk_and_upsert() -> None:
    """Index the allowed roots (worker thread): pruned walk, ONE transaction,
    then a bounded batch of thumbnail/waveform pre-generation so page renders
    never generate media themselves."""
    seen: set = set()
    rows = []
    for root in paths.ALLOWED_ROOTS:
        if not root.exists():
            continue
        skip = root / "_webui"  # runtime tree: thumbs/logs/uploads/db
        skip_name = skip.name
        for dirpath, dirnames, filenames in os.walk(root):
            if skip_name in dirnames and Path(dirpath) == skip.parent:
                dirnames.remove(skip_name)  # never descend into the runtime tree
            for filename in filenames:
                file = Path(dirpath) / filename
                kind = classify(file)
                if kind is None:
                    continue
                try:
                    stat = file.stat()
                except OSError:
                    continue
                try:
                    rel = file.relative_to(paths.REPO_ROOT).as_posix()
                except ValueError:
                    # Test layouts may place a root outside REPO_ROOT.
                    rel = (Path(root.name) / file.relative_to(root)).as_posix()
                seen.add(rel)
                rows.append((rel, kind, stat.st_mtime, stat.st_size))
    db.upsert_many(rows)
    db.prune_outputs(seen)
    _pregen_missing(limit=24)


def _pregen_missing(limit: int) -> None:
    """Pre-generate thumbnails/waveforms for indexed assets lacking them.

    Called from the walk (worker thread) with a small per-pass budget; larger
    backlogs are drained by the background task refresh() schedules.
    """
    paths.THUMB_DIR.mkdir(parents=True, exist_ok=True)
    for rel in db.outputs_missing_media(limit):
        path = paths.REPO_ROOT / rel
        if classify(path) == "image":
            thumbnail(path, create=True)
        elif path.suffix.lower() == ".wav":
            waveform(path, create=True)


def pregen_background() -> None:
    """Drain the whole missing-media backlog without a per-pass cap."""
    _pregen_missing(limit=0)


# ------------------------------------------------------------- thumbnails --

def _cache_name(path: Path) -> str:
    digest = hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:16]
    if path.exists():
        return f"{digest}_{int(path.stat().st_size >> 10)}.webp"
    return f"{digest}.webp"


def _is_fresh(target: Path, source: Path) -> bool:
    """True when the cache entry exists and is not older than its source."""
    try:
        return target.stat().st_mtime >= source.stat().st_mtime
    except OSError:
        return False


def thumbnail(path: Path, create: bool = False) -> Optional[str]:
    """WebP thumbnail URL for images; cache-hit only unless create=True.

    Page renders MUST use create=False (generation happens in the indexer's
    background pre-generation, never in a request).
    """
    kind = classify(path)
    if kind != "image":
        return None
    name = _cache_name(path)
    target = paths.THUMB_DIR / name
    if not _is_fresh(target, path):
        if not create:
            return None
        try:
            with Image.open(path) as img:
                img.thumbnail((480, 480))
                save = img if img.mode in ("RGB", "RGBA") else img.convert("RGB")
                save.save(target, "WEBP", quality=80)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
            # SyntaxError: Pillow's answer to some corrupt PNG chunks.
            logger.debug("webui: thumbnail failed for %s: %s", path, exc)
            return None
    return f"/thumbs/{name}"


def waveform(path: Path, bars: int = 180, width: int = 640, height: int = 120,
             create: bool = False) -> Optional[str]:
    """Waveform PNG URL for PCM .wav files (stdlib wave + PIL), cached."""
    if path.suffix.lower() != ".wav":
        return None
    name = _cache_name(path).replace(".webp", "_wave.png")
    target = paths.THUMB_DIR / name
    if _is_fresh(target, path):
        return f"/thumbs/{target.name}"
    if not create:
        return None
    try:
        peaks = _wav_peaks(path, bars)
        if peaks is None:
            return None
        norm = float(peaks.max()) or 1.0
        img = Image.new("RGB", (width, height), (10, 11, 15))
        draw = ImageDraw.Draw(img)
        bar_w = max(2, width // len(peaks))
        midline = height // 2
        for index, peak in enumerate(peaks):
            length = max(2, int((peak / norm) * (height // 2 - 6)))
            x = index * bar_w
            draw.rectangle(
                (x, midline - length, x + max(1, bar_w - 2), midline + length),
                fill=(245, 165, 36),
            )
        img.save(target, "PNG")
    except (OSError, EOFError, wave.Error, ValueError) as exc:
        logger.debug("webui: waveform failed for %s: %s", path, exc)
        return None
    return f"/thumbs/{target.name}"


def _wav_peaks(path: Path, bars: int) -> Optional[np.ndarray]:
    """Absolute peak of each of the `bars` equal slices (8/16/24/32-bit PCM)."""
    with wave.open(str(path), "rb") as handle:
        frames = handle.getnframes()
        channels = handle.getnchannels() or 1
        sample_width = handle.getsampwidth()
        if frames == 0 or sample_width not in (1, 2, 3, 4) or frames > 30_000_000:
            return None
        data = handle.readframes(frames)
    raw = np.frombuffer(data, dtype=np.uint8)
    raw = raw[: len(raw) // (channels * sample_width) * channels * sample_width]
    if sample_width == 1:
        samples = raw.astype(np.float32) - 128.0
    elif sample_width == 3:
        # Left-align the 3 bytes in an int32: the sign bit lands in place.
        padded = np.zeros((len(raw) // 3, 4), dtype=np.uint8)
        padded[:, 1:] = raw.reshape(-1, 3)
        samples = padded.view("<i4").ravel().astype(np.float32)
    else:
        samples = raw.view(f"<i{sample_width}").astype(np.float32)
    if not len(samples):
        return None
    per_bar = max(1, len(samples) // channels // bars) * channels
    samples = np.abs(samples[: per_bar * bars])
    return np.maximum.reduceat(samples, np.arange(0, len(samples), per_bar))
