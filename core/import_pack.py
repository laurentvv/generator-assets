#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verified multi-file pack import — never overwrite, atomic rename.

Ported from azakhary/humanoit's scripts/packages.mjs importPack and
services/content-store.mjs install flow: every member is hashed while it is
copied into a sibling temp dir, the manifest is written LAST (it is the
pointer that makes a set of blobs "installed"), and the whole directory is
moved into place with a single rename. A crash mid-import leaves an invisible
self-healing state; the destination is never partially or silently replaced
("Destination already exists. No files were replaced.").
"""

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

from core.model_pins import SHA256_RE, file_sha256

MANIFEST_NAME = "manifest.json"
PACK_FORMAT_TAG = "generator-assets-import-pack-1"


class PackError(Exception):
    """Deliberate, user-safe pack import failure (nothing was replaced)."""


class PackExistsError(PackError):
    """Destination already present — import refused, no files replaced."""


def read_pack_manifest(target: str) -> Dict[str, Any]:
    """Reads and validates the manifest of an installed pack."""
    manifest_path = Path(target) / MANIFEST_NAME
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PackError(f"Unreadable pack manifest at {manifest_path}: {e}") from e
    if not isinstance(data, dict) or data.get("format") != PACK_FORMAT_TAG:
        raise PackError(f"Pack manifest format tag must be {PACK_FORMAT_TAG!r}")
    return data


def import_pack(
    source_dir: str,
    target_dir: str,
    pins: Dict[str, Dict[str, Any]],
    manifest_extra: Optional[Dict[str, Any]] = None,
    allow_extra_files: bool = False,
) -> None:
    """Installs a verified multi-file pack from source_dir into target_dir.

    pins: {filename: {bytes, sha256}} — the exact reviewed contents. Each
    member is copied into a sibling temp dir while being hashed; a mismatch
    aborts with everything cleaned up. On success the manifest (with the pins,
    written last) travels with the rename, so `read_pack_manifest` can always
    re-verify an installed pack.
    """
    source = Path(source_dir)
    target = Path(target_dir)
    if not source.is_dir():
        raise PackError(f"Source pack directory not found: {source}")
    if target.exists():
        raise PackExistsError(f"Destination already exists: {target}. No files were replaced.")
    # Realpath guard (humanoit package-store pathFor): a planted symlink must
    # not redirect the source root away from the reviewed location.
    # NOTE: os.path.realpath() resolves symlinks while os.path.abspath() does
    # NOT — comparing against abspath is what makes the guard fire (Path.
    # resolve() would resolve symlinks too and the check would never trigger;
    # Kilo review of PR #105).
    if os.path.realpath(source) != os.path.abspath(source):
        raise PackError(f"Source directory is a link: {source}")

    for name in pins:
        if os.path.basename(name) != name or name in (".", ".."):
            raise PackError(f"Pin name must be a bare filename: {name!r}")
        pin = pins[name]
        if not SHA256_RE.fullmatch(str(pin.get("sha256", ""))):
            raise PackError(f"Pin for {name!r}: sha256 must be 64 hex chars")
        if not isinstance(pin.get("bytes"), int) or pin["bytes"] <= 0:
            raise PackError(f"Pin for {name!r}: bytes must be a positive integer")

    present = {p.name for p in source.iterdir()}
    extras = present - set(pins)
    if extras and not allow_extra_files:
        raise PackError(
            f"Unrecognized extra file(s) in source: {sorted(extras)}. "
            "Pass allow_extra_files=True only after reviewing them."
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".stage-", dir=target.parent))
    try:
        for name, pin in pins.items():
            src = source / name
            if os.path.realpath(src) != os.path.abspath(src):
                raise PackError(f"Source member is a link: {src}")
            fd = os.open(stage / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            written = 0
            h = hashlib.sha256()
            with os.fdopen(fd, "wb") as out, open(src, "rb") as f:
                for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
                    out.write(block)
                    h.update(block)
                    written += len(block)
            if written != pin["bytes"]:
                raise PackError(
                    f"{name}: SIZE MISMATCH (got {written}, pin says {pin['bytes']}) — nothing installed."
                )
            if h.hexdigest() != pin["sha256"]:
                raise PackError(
                    f"{name}: SHA-256 MISMATCH (got {h.hexdigest()[:12]}…) — nothing installed."
                )
        # Manifest LAST (content-store.mjs:88-104 ordering rule): writing it
        # only after every member is in place makes a crash mid-import
        # invisible and self-healing.
        manifest = {"format": PACK_FORMAT_TAG, "pins": pins}
        if manifest_extra:
            manifest.update(manifest_extra)
        with open(stage / MANIFEST_NAME, "w", encoding="utf-8", newline="\n") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False, sort_keys=True)
            f.write("\n")
        try:
            os.rename(stage, target)
            stage = None  # type: ignore[assignment]
        except OSError as e:
            raise PackExistsError(
                f"Destination appeared during install: {target} ({e}). No files were replaced."
            ) from e
    finally:
        if stage is not None and stage.exists():
            shutil.rmtree(stage, ignore_errors=True)


def verify_pack(target: str) -> Dict[str, str]:
    """Re-verifies every member of an installed pack against its own manifest."""
    manifest = read_pack_manifest(target)
    statuses: Dict[str, str] = {}
    for name, pin in manifest["pins"].items():
        path = str(Path(target) / name)
        if not os.path.isfile(path):
            statuses[name] = "missing"
            continue
        if os.path.getsize(path) != pin["bytes"]:
            statuses[name] = "size_mismatch"
            continue
        statuses[name] = (
            "verified" if file_sha256(path) == pin["sha256"] else "hash_mismatch"
        )
    return statuses
