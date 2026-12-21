#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reviewed pin catalog for model/engine downloads (data/model_pins.json).

Ported from azakhary/humanoit's verified-download subsystem
(services/package-catalog.mjs pin schema, services/package-store.mjs
read-verified discipline, scripts/package-audit.mjs manifest bounds): every
download/install verifies its bytes against a hand-reviewed pin — exact size
AND SHA-256 recorded BEFORE the download, checked AFTER — instead of trusting
whatever the server returned. A model whose upstream re-quantization changed
the bytes no longer silently replaces the validated one: add the new pin,
keep the old one under "legacy".

Catalog shape (format tag "generator-assets-model-pins-1"):

    {
      "format": "generator-assets-model-pins-1",
      "pins": {
        "audio-cpp/mossformer2-se-48k-f32.gguf": {
          "group": "mossformer2",
          "path": "C:/Modeles_LLM/MossFormer2-GGUF/mossformer2-se-48k-f32.gguf",
          "url": "https://huggingface.co/.../resolve/main/mossformer2-se-48k-f32.gguf",
          "bytes": 226123456,
          "sha256": "<64 hex>",
          "publisher": "audio-cpp",
          "license": "Apache-2.0",
          "revision": "v0.9.5"
        }
      }
    }

Older still-accepted byte formats of the same file may be listed under
"legacy" / "original" / "previous" (humanoit `fileVersions`). Pins are matched
by the (bytes, sha256) PAIR — a file whose size matches one version and whose
digest matches another is rejected, not "any known hash".
"""

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

REPO_ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = REPO_ROOT / "data" / "model_pins.json"

FORMAT_TAG = "generator-assets-model-pins-1"
KEY_RE = re.compile(r"^[\w][\w./-]{0,158}$")
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
MAX_PINS = 512
MAX_BYTES = 512 * 2**30
QUEUE_ERREUR_VERDICT = 240  # bounded report lines, humanoit error-message style


class PinCatalogError(Exception):
    """Deliberate, user-safe error: catalog schema or pin mismatch.

    Only this crosses CLI/script boundaries (humanoit CommandError pattern) —
    internal errors may carry local paths and are never forwarded as-is.
    """


def file_sha256(path: str) -> str:
    """Streaming SHA-256 of a file on disk (verify pass, 8 MiB blocks)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


HF_TREE_PAGE = 50          # API page size (observed)
HF_TREE_MAX_ENTRIES = 5000  # runaway cap: the biggest monorepos stay far below


def hf_tree_entries(owner_repo: str, revision: str = "main", *,
                    datasets: bool = False) -> List[Dict[str, Any]]:
    """All tree entries of a HF repo, FOLLOWING Link pagination.

    The tree API returns 50 entries per page with a `Link: …; rel="next"`
    header (observed on audio-cpp/audio.cpp-gguf): a non-paginated consumer
    silently misses everything past the first page — e.g. any family stored
    under a subfolder of the org monorepo. `expand=true` is REQUIRED for the
    `lfs` {oid, size} metadata on the current API. URLs are built only from
    the validated owner/repo (humanoit character-download.mjs rule).
    """
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", owner_repo):
        raise PinCatalogError(f"Invalid HF repo id: {owner_repo!r}")
    kind = "datasets" if datasets else "models"
    url = f"https://huggingface.co/api/{kind}/{owner_repo}/tree/{revision}"
    params: Optional[Dict[str, str]] = {"recursive": "true", "expand": "true"}
    entries: List[Dict[str, Any]] = []
    while url:
        rep = requests.get(url, params=params, timeout=60)
        rep.raise_for_status()
        entries.extend(rep.json())
        if len(entries) > HF_TREE_MAX_ENTRIES:
            raise PinCatalogError(f"HF tree of {owner_repo} exceeds {HF_TREE_MAX_ENTRIES} entries")
        url = rep.links.get("next", {}).get("url")
        params = None  # the next link carries its own query string
    return entries


def _validate_entry(key: str, entry: Any) -> None:
    if not isinstance(entry, dict):
        raise PinCatalogError(f"Pin '{key}': entry must be an object")
    if not KEY_RE.fullmatch(key):
        raise PinCatalogError(f"Pin key '{key}': must match ^[word][word./-]{{0,158}}$ (no '..')")
    if ".." in key:
        raise PinCatalogError(f"Pin key '{key}': '..' is forbidden (path traversal)")
    if not SHA256_RE.fullmatch(str(entry.get("sha256", ""))):
        raise PinCatalogError(f"Pin '{key}': sha256 must be 64 lowercase hex chars")
    size = entry.get("bytes")
    if not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= MAX_BYTES:
        raise PinCatalogError(f"Pin '{key}': bytes must be an integer in (0, {MAX_BYTES}]")
    url = entry.get("url")
    if url is not None:
        if not isinstance(url, str) or not url.startswith("https://") or "@" in url:
            raise PinCatalogError(f"Pin '{key}': url must be https without embedded credentials")
    for legacy_key in ("legacy", "original"):
        legacy = entry.get(legacy_key)
        if legacy is not None:
            if not isinstance(legacy, dict) or not SHA256_RE.fullmatch(str(legacy.get("sha256", ""))):
                raise PinCatalogError(f"Pin '{key}': {legacy_key} must carry a sha256 pin")
    previous = entry.get("previous")
    if previous is not None and not isinstance(previous, list):
        raise PinCatalogError(f"Pin '{key}': previous must be a list of pins")


def load_catalog(path: Optional[os.PathLike] = None) -> Dict[str, Any]:
    """Loads and fully validates the pin catalog before anything trusts it.

    Every schema bound is enforced at load time (humanoit manifest-parsing
    discipline): format tag, key shape, digest shape, byte bounds, https-only
    URLs. Raises PinCatalogError on the first violation.
    """
    catalog_path = Path(path) if path else CATALOG_PATH
    if not catalog_path.is_file():
        raise PinCatalogError(
            f"Pin catalog not found: {catalog_path} — seed it with scripts/model_pins.py seed-repo"
        )
    try:
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        raise PinCatalogError(f"Pin catalog unreadable: {e}") from e
    if not isinstance(data, dict) or data.get("format") != FORMAT_TAG:
        raise PinCatalogError(f"Pin catalog: format tag must be {FORMAT_TAG!r}")
    pins = data.get("pins")
    if not isinstance(pins, dict) or not pins:
        raise PinCatalogError("Pin catalog: 'pins' must be a non-empty object")
    if len(pins) > MAX_PINS:
        raise PinCatalogError(f"Pin catalog: {len(pins)} pins exceeds the {MAX_PINS} cap")
    for key, entry in pins.items():
        _validate_entry(key, entry)
    return data


def file_versions(entry: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Flattens [entry, legacy, original, *previous] — accepted byte formats."""
    versions = [entry]
    for field in ("legacy", "original"):
        if isinstance(entry.get(field), dict):
            versions.append(entry[field])
    for prev in entry.get("previous", []) or []:
        if isinstance(prev, dict):
            versions.append(prev)
    return versions


def matches_hash(entry: Dict[str, Any], size: int, digest: str) -> bool:
    """True iff the (bytes, sha256) PAIR matches one accepted version.

    The size acts as a cheap pre-filter and version discriminator: a file
    whose size matches version A and whose digest matches version B is
    rejected (humanoit package-catalog.mjs:30-36).
    """
    return any(
        v.get("bytes") == size and str(v.get("sha256", "")).lower() == digest.lower()
        for v in file_versions(entry)
    )


def verify_file(path: str, entry: Dict[str, Any]) -> str:
    """Status of one file against its pin: verified | missing | size_mismatch | hash_mismatch.

    The (bytes, sha256) pair is matched across ALL accepted versions (main,
    legacy, previous): a local copy that is an older still-accepted revision
    verifies, and the size-vs-primary comparison only discriminates the error
    message when NO version matches.
    """
    if not os.path.isfile(path):
        return "missing"
    size = os.path.getsize(path)
    digest = file_sha256(path)
    if matches_hash(entry, size, digest):
        return "verified"
    if entry.get("bytes") is not None and size != entry["bytes"]:
        return "size_mismatch"
    return "hash_mismatch"


def upsert_pin(path: os.PathLike, key: str, entry: Dict[str, Any]) -> None:
    """Atomically writes/updates one pin (tmp file + os.replace, crash-safe).

    A failed write leaves the previous catalog intact — never a half-written
    manifest pointing at unpinned bytes.
    """
    catalog_path = Path(path)
    if catalog_path.is_file():
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
        if data.get("format") != FORMAT_TAG:
            raise PinCatalogError(f"Existing catalog has wrong format tag: {catalog_path}")
    else:
        data = {"format": FORMAT_TAG, "pins": {}}
    pins = data.setdefault("pins", {})
    _validate_entry(key, entry)
    pins[key] = entry
    if len(pins) > MAX_PINS:
        raise PinCatalogError(f"Refusing to grow the catalog beyond {MAX_PINS} pins")
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = catalog_path.parent / f".{catalog_path.name}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=2, ensure_ascii=False, sort_keys=True)
            f.write("\n")
        os.replace(tmp, catalog_path)
    finally:
        if tmp.exists():
            tmp.unlink()


def check_inventory(catalog: Dict[str, Any], group: Optional[str] = None) -> List[str]:
    """Inventory doctor lines (humanoit scripts/packages.mjs checkPack format).

    One line per group: `Group · n/count verified · size · status`, then the
    detail of every missing/corrupt pin. Returns the lines; the caller decides
    the exit code.
    """
    pins = catalog["pins"]
    if group:
        pins = {k: v for k, v in pins.items() if v.get("group") == group}
    groups: Dict[str, List[Any]] = {}
    for key, entry in pins.items():
        groups.setdefault(str(entry.get("group", key.rsplit("/", 1)[0])), []).append((key, entry))
    lines: List[str] = []
    problems: List[str] = []
    for name in sorted(groups):
        members = groups[name]
        verified, installed, total_bytes = 0, 0, 0
        for key, entry in members:
            if not entry.get("path"):
                continue  # pin without local copy: future download reference, not an install
            installed += 1
            status = verify_file(entry["path"], entry)
            if status == "verified":
                verified += 1
                total_bytes += entry["bytes"]
            elif status == "missing":
                problems.append(f"{key}: missing at {entry['path']}")
            elif status == "size_mismatch":
                problems.append(
                    f"{key}: SIZE MISMATCH at {entry['path']} "
                    f"(got {os.path.getsize(entry['path'])}, pin says {entry['bytes']})"
                )
            else:
                problems.append(f"{key}: HASH MISMATCH at {entry['path']} — do NOT run, re-download")
        size_gb = total_bytes / 2**30
        lines.append(f"{name} · {verified}/{len(members)} verified "
                     f"({len(members) - installed} not installed) · {size_gb:.2f} GB")
    if problems:
        lines.append("")
        lines.extend(f"  ✗ {p}" for p in problems[:QUEUE_ERREUR_VERDICT])
    return lines


def gate_release_asset(
    slug: str,
    asset_name: str,
    path: str,
    record: bool = False,
    catalog_path: Optional[os.PathLike] = None,
) -> "tuple[bool, str]":
    """Verify a downloaded release asset against its pin; optionally record it.

    Fail-closed: an unreadable catalog or a (bytes, sha256) mismatch returns
    (False, …) and the CALLER must delete the archive and abort the install —
    a green gate means "pinned bytes", a missing pin means "trusted this once,
    pin it with record=True once validated". Recording writes the digest of
    THIS download as the reference — call it only on bytes you accept.
    """
    catalog_file = Path(catalog_path) if catalog_path else CATALOG_PATH
    key = f"{slug}/{asset_name}"
    if not catalog_file.is_file():
        if record:
            upsert_pin(catalog_file, key, {"group": slug, "path": str(path).replace("\\", "/"),
                                           "bytes": os.path.getsize(path),
                                           "sha256": file_sha256(path)})
            return True, f"no catalog existed — pin recorded anyway: {key}"
        return True, f"no pin for {key} (no catalog) — bytes trusted; pin this download with --record-pin"
    try:
        catalog = load_catalog(catalog_file)
    except PinCatalogError as e:
        return False, f"pin catalog unreadable ({e}) — fix data/model_pins.json before installing"
    entry = catalog["pins"].get(key)
    if entry is None:
        if record:
            upsert_pin(catalog_file, key, {"group": slug, "path": str(path).replace("\\", "/"),
                                           "bytes": os.path.getsize(path),
                                           "sha256": file_sha256(path)})
            return True, f"no previous pin — recorded: {key}"
        return True, f"no pin for {key} — bytes trusted; pin this download with --record-pin"
    status = verify_file(path, entry)
    if status == "verified":
        return True, f"pin verified: {key}"
    return False, (
        f"{status.upper()} for {key} — the downloaded archive does not match the pinned bytes "
        "(upstream re-upload or corrupted download). Do NOT install; delete it and re-run to re-download."
    )
