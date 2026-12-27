#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Parallel chunked download over HTTP Range for large files (HF,
ModelScope…). Works around the single-connection CDN throttling observed on
Hugging Face (drop from 18 MB/s to ~0.6 MB/s after a few GiB): 10 parallel
connections hold ~112 MB/s.

- Reuses any .part prefix left by curl/audiocpp (-C -)
- 128 MB segments written directly at their offset into the final file
- Resumable: JSON state per segment (can be re-run as-is)
- Checks the final size before promoting the file
- SHA-256 integrity gate: the file is hashed BEFORE promotion and compared
  against an expected digest — explicit `--sha256` pin, else auto-resolved
  from the Hugging Face LFS metadata (models and datasets). No pin available
  → the digest is computed and printed so it can be recorded. On mismatch:
  the partial is deleted and NOTHING is promoted (verified-downloader pattern
  ported from azakhary/humanoit, package-download.mjs)

Usage:
  uv run python scripts/telecharger_gros_fichier_parallele.py <url> <destination> [nb_travailleurs] [--sha256 <hex>]
  uv run python scripts/telecharger_gros_fichier_parallele.py --pin <catalog-key> [--record-pin] [nb_travailleurs]
    (--pin: url/destination/sha256 all come from data/model_pins.json, via core.model_pins)
Example:
  uv run python scripts/telecharger_gros_fichier_parallele.py \
    "https://modelscope.cn/models/HereIsMark/audio.cpp-gguf/resolve/master/ACE-Step1.5-GGUF/xl-turbo/ace-step-1.5-xl-turbo-bf16.gguf" \
    "C:\\Modeles_LLM\\ACE-Step1.5-GGUF\\xl-turbo\\ace-step-1.5-xl-turbo-bf16.gguf"
"""

import argparse
import hashlib
import json
import os
import queue
import re
import sys
import threading
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

for f in (sys.stdout, sys.stderr):
    if hasattr(f, "reconfigure"):
        f.reconfigure(encoding="utf-8", errors="replace")

TAILLE_SEG = 128 * 1024 * 1024
NB_TRAVAILLEURS_DEFAUT = 10

verrou_imp = threading.Lock()


def log(msg: str):
    with verrou_imp:
        print(msg, flush=True)


def taille_totale(url: str) -> int:
    r = requests.head(url, allow_redirects=True, timeout=30)
    r.raise_for_status()
    taille = r.headers.get("Content-Length")
    if taille:
        return int(taille)
    # Some CDNs only give the size via Range
    r = requests.get(url, headers={"Range": "bytes=0-0"}, allow_redirects=True, timeout=30)
    r.raise_for_status()
    plage = r.headers.get("Content-Range", "")
    return int(plage.rsplit("/", 1)[-1])


HF_RESOLVE_RE = re.compile(
    r"^https?://huggingface\.co/(?:datasets/)?"
    r"(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)/resolve/"
    r"(?P<revision>[\w.-]+)/(?P<filename>.+?)(?:\?.*)?$"
)


def resolve_hf_sha256(url: str) -> str | None:
    """Resolve the expected SHA-256 of a Hugging Face LFS file from the HF API.

    Accepts model and dataset resolve URLs. Returns None (with a logged
    reason) for non-HF URLs, API errors, or files without an LFS pointer —
    the caller then falls back to compute-and-print, so a metadata hiccup
    never fails a download. Delegates to core.model_pins.hf_tree_entries
    (Link pagination + expand=true), so monorepo subfolders are covered.
    """
    m = HF_RESOLVE_RE.match(url)
    if not m:
        log("ℹ️  Not a Hugging Face resolve URL — pass --sha256 to pin the digest.")
        return None
    try:
        from core.model_pins import hf_tree_entries
        entries = hf_tree_entries(f"{m['owner']}/{m['repo']}", m["revision"],
                                  datasets="/datasets/" in url)
        for entry in entries:
            if entry.get("path") == m["filename"] and entry.get("lfs"):
                oid = entry["lfs"].get("oid", "")
                if re.fullmatch(r"[a-f0-9]{64}", oid):
                    return oid
    except Exception as e:
        log(f"⚠️  HF metadata lookup failed ({e}) — digest will be computed and printed instead.")
        return None
    log("ℹ️  No LFS pointer for this file (small file?) — pass --sha256 to pin the digest.")
    return None


def file_sha256(path: str) -> str:
    """Streaming SHA-256 of a file on disk (verify pass before promotion)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloc in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(bloc)
    return h.hexdigest()


def preparer_fichier(dest: str, total: int) -> int:
    """Preallocates the file and copies any .part prefix into it. Returns its size."""
    prefix = 0
    part = dest + ".part"
    if os.path.exists(part):
        prefix = os.path.getsize(part)
    if os.path.exists(dest + ".download") and os.path.getsize(dest + ".download") == total:
        return prefix  # already preallocated (resume)

    log(f"📂 Preallocating {total / 2**30:.2f} GiB (.part prefix: {prefix / 2**30:.2f} GiB)...")
    with open(dest + ".download", "wb") as f:
        f.truncate(total)
    if prefix:
        if prefix > total:
            raise RuntimeError(".part prefix larger than the expected file?!")
        with open(part, "rb") as src, open(dest + ".download", "r+b") as dst:
            reste = prefix
            while reste > 0:
                bloc = src.read(min(8 * 1024 * 1024, reste))
                if not bloc:
                    break
                dst.write(bloc)
                reste -= len(bloc)
    return prefix


def travailleur(num: int, url: str, file_segments: "queue.Queue", total: int, etat: dict,
                verrou_etat: threading.Lock, compteurs: dict, dest: str):
    session = requests.Session()
    handle = open(dest + ".download", "r+b")
    try:
        while True:
            try:
                i_seg = file_segments.get_nowait()
            except queue.Empty:
                return
            debut = i_seg * TAILLE_SEG
            fin = min(debut + TAILLE_SEG, total) - 1
            for essai in range(1, 6):
                try:
                    rep = session.get(url, headers={"Range": f"bytes={debut}-{fin}"},
                                      stream=True, timeout=(15, 90))
                    if rep.status_code not in (200, 206):
                        raise RuntimeError(f"HTTP {rep.status_code}")
                    handle.seek(debut)
                    for bloc in rep.iter_content(chunk_size=1024 * 1024):
                        handle.write(bloc)
                    if handle.tell() != fin + 1:
                        raise RuntimeError(f"segment {i_seg} incomplete ({handle.tell()} != {fin + 1})")
                    with verrou_etat:
                        etat["segments_finis"].append(i_seg)
                        tmp = dest + f".etat.{hashlib.md5(url.encode()).hexdigest()[:8]}.json.tmp"
                        with open(tmp, "w", encoding="utf-8") as f_etat:
                            json.dump(etat, f_etat)
                        os.replace(tmp, dest + f".etat.{hashlib.md5(url.encode()).hexdigest()[:8]}.json")
                        compteurs["octets"] += fin + 1 - debut
                        ecoule = max(1e-9, time.time() - compteurs["t0"])
                        fait = compteurs["octets"]
                        log(f"✅ segment {i_seg} ({(fin + 1 - debut) / 2**20:.0f} MB) — "
                            f"{fait / 2**30:.2f} GiB, {fait / ecoule / 2**20:.1f} MB/s avg.")
                    break
                except Exception as e:
                    if essai == 5:
                        log(f"❌ segment {i_seg} abandoned after 5 attempts: {e}")
                        with verrou_etat:
                            compteurs["echecs"] += 1
                    else:
                        time.sleep(2 * essai)
    finally:
        handle.close()


def telecharger(url: str, dest: str, nb_travailleurs: int = NB_TRAVAILLEURS_DEFAUT,
                sha256_attendu: str | None = None, bytes_attendus: int | None = None):
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    chemin_etat = dest + f".etat.{hashlib.md5(url.encode()).hexdigest()[:8]}.json"

    # Integrity pin: explicit --sha256 wins, else resolve from HF LFS metadata.
    if sha256_attendu is None:
        sha256_attendu = resolve_hf_sha256(url)
        if sha256_attendu:
            log(f"🔒 SHA-256 pin from Hugging Face metadata: {sha256_attendu}")

    # Idempotence: destination already present AND pin-verified → skip entirely
    # (zero network). A file that exists without a verifiable digest is
    # re-downloaded: unverified bytes never get a free pass.
    if os.path.exists(dest) and sha256_attendu:
        digest = file_sha256(dest)
        if digest == sha256_attendu:
            log(f"✅ {dest} already present and SHA-256 verified — skipping download "
                "(delete it to force a re-download).")
            return
        log(f"⚠️  {dest} exists but does NOT match the pin ({digest[:12]}…) — re-downloading over it.")

    total = taille_totale(url)
    if bytes_attendus is not None and total != bytes_attendus:
        raise RuntimeError(
            f"Server size disagrees with the pin: {total} != {bytes_attendus} — "
            "upstream may have been re-uploaded; do NOT proceed without review."
        )
    log(f"🌐 {url}")
    log(f"   Total size: {total} bytes ({total / 2**30:.2f} GiB)")
    prefix = preparer_fichier(dest, total)

    etat = {"segments_finis": []}
    if os.path.exists(chemin_etat):
        with open(chemin_etat, encoding="utf-8") as f:
            etat = json.load(f)
    finis = set(etat["segments_finis"])
    seg_depart = -(-prefix // TAILLE_SEG)  # ceil: segments overlapping the prefix are redone
    segments = [i for i in range(seg_depart, -(-total // TAILLE_SEG)) if i not in finis]
    log(f"🧩 {len(finis)} segment(s) already done, {len(segments)} to download "
        f"({len(segments) * TAILLE_SEG / 2**30:.2f} GiB max)")

    if segments:
        file_segments: "queue.Queue" = queue.Queue()
        for s in segments:
            file_segments.put(s)
        compteurs = {"octets": 0, "echecs": 0, "t0": time.time()}
        verrou_etat = threading.Lock()
        fils = [threading.Thread(target=travailleur,
                                 args=(n, url, file_segments, total, etat, verrou_etat, compteurs, dest),
                                 daemon=True)
                for n in range(nb_travailleurs)]
        for fil in fils:
            fil.start()
        for fil in fils:
            fil.join()
        if compteurs["echecs"]:
            raise RuntimeError(f"{compteurs['echecs']} segment(s) failed — run again to resume.")

    if os.path.getsize(dest + ".download") != total:
        raise RuntimeError(f"Unexpected final size: {os.path.getsize(dest + '.download')} != {total}")
    digest = file_sha256(dest + ".download")
    if sha256_attendu and digest != sha256_attendu:
        # Corrupted segment(s): never promote, never keep silently corrupt bytes.
        for residu in (dest + ".download", chemin_etat):
            if os.path.exists(residu):
                os.remove(residu)
        raise RuntimeError(
            f"SHA-256 MISMATCH: got {digest}, expected {sha256_attendu} — "
            "partial deleted, NOTHING was promoted. Re-run to restart clean."
        )
    if sha256_attendu:
        log(f"✅ SHA-256 verified: {digest}")
    else:
        log(f"ℹ️  SHA-256 (no pin provided — record it): {digest}")
    # Bounded retry on the final promotion: Defender/the Windows indexer can
    # hold the .download file for a few seconds right after the last write,
    # and os.replace then fails with PermissionError — at that point the whole
    # multi-GiB download is already SHA-verified, so retry instead of losing
    # it (pattern ported from YUZU Creator Studio's _rename_retry).
    for tentative in range(10):
        try:
            os.replace(dest + ".download", dest)
            break
        except PermissionError:
            if tentative == 9:
                raise
            time.sleep(1.0)
    for residu in (dest + ".part", chemin_etat):
        if os.path.exists(residu):
            os.remove(residu)
    log(f"🎉 SUCCESS: {dest} ({os.path.getsize(dest) / 2**30:.2f} GiB, SHA-256 {digest})")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    parser = argparse.ArgumentParser(
        description="Parallel chunked download with SHA-256 verification before promotion.")
    parser.add_argument("url", nargs="?", default=None)
    parser.add_argument("destination", nargs="?", default=None)
    parser.add_argument("nb_travailleurs", nargs="?", type=int, default=NB_TRAVAILLEURS_DEFAUT)
    parser.add_argument("--sha256", dest="sha256_attendu", default=None,
                        help="expected SHA-256 hex digest (else auto-resolved for HF URLs)")
    parser.add_argument("--pin", dest="catalog_key", default=None,
                        help="catalog key in data/model_pins.json: url/dest/sha256 come from the pin")
    parser.add_argument("--record-pin", action="store_true",
                        help="after a verified download, upsert the pin: under the --pin key, "
                             "else under auto/<filename>")
    args = parser.parse_args()

    url, dest = args.url, args.destination
    sha256_attendu, bytes_attendus = args.sha256_attendu, None
    try:
        from core.model_pins import load_catalog, upsert_pin
        catalog_dispo = True
    except ImportError:
        catalog_dispo = False

    if args.catalog_key:
        if not catalog_dispo:
            parser.error("--pin needs the repository core (core.model_pins importable)")
        pin = load_catalog()["pins"].get(args.catalog_key)
        if pin is None:
            print(f"✗ Unknown pin: {args.catalog_key} — list keys in data/model_pins.json")
            sys.exit(1)
        url = pin.get("url")
        if not url:
            print(f"✗ Pin {args.catalog_key!r} has no url — add one with "
                  "scripts/model_pins.py record or edit data/model_pins.json")
            sys.exit(1)
        # With --pin the first positional is the DESTINATION (url comes from the pin).
        dest = pin.get("path") or args.destination or args.url
        if not dest:
            parser.error(f"pin {args.catalog_key!r} has no local path — pass <destination>")
        sha256_attendu, bytes_attendus = pin["sha256"], pin["bytes"]
        log(f"📌 Pin catalog: {args.catalog_key} → {dest}")

    if not url or not dest:
        parser.error("provide <url> <destination>, or --pin <catalog-key>")

    telecharger(url, dest, args.nb_travailleurs, sha256_attendu, bytes_attendus)

    if args.record_pin:
        if not catalog_dispo:
            parser.error("--record-pin needs the repo (core importable)")
        record_key = args.catalog_key or f"auto/{os.path.basename(dest)}"
        # Preserve an existing pin's group: recording an update must not
        # silently move the entry to another inventory group.
        existing = load_catalog()["pins"].get(record_key, {})
        entry = {
            "group": existing.get("group", record_key.rsplit("/", 1)[0]),
            "path": os.path.abspath(dest).replace("\\", "/"),
            "url": url,
            "bytes": os.path.getsize(dest),
            "sha256": file_sha256(dest),
        }
        upsert_pin(Path(__file__).resolve().parents[1] / "data" / "model_pins.json",
                   record_key, entry)
        log(f"📌 Pin recorded: {record_key} → data/model_pins.json")


if __name__ == "__main__":
    main()
