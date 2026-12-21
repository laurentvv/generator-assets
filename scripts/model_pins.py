#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pin catalog CLI: inventory doctor, HF seeding, pin recording, pack import.

Subcommands:
  check                 verify every pinned local file (grouped report, exit 1 on any failure)
  seed-repo <owner/name [--root DIR] [--prefix SUBPATH] [--license L] [--revision R]
                        pin every LFS file of a HF repo from the API metadata
                        (bytes + sha256 from the source of truth); with --root,
                        local files of the same name are hashed and cross-checked
  record <key> <file> [--url U] [--license L] [--publisher P] [--revision R]
                        record a pin for an already-downloaded local file
  import-pack <source> <dest> --prefix <key-prefix>
                        verified multi-file install from the catalog (mkdtemp +
                        pins + atomic rename, never overwrites — core/import_pack.py)

Catalog: data/model_pins.json (schema in core/model_pins.py).
Seed sources are ONLY the HF metadata APIs — no guessed URL, no guessed digest;
a local file whose hash disagrees with the upstream pin is reported loudly and
the pin still records the UPSTREAM value (the local copy is the suspect).
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests  # noqa: E402

from core.import_pack import PackError, import_pack, verify_pack  # noqa: E402
from core.model_pins import (  # noqa: E402
    CATALOG_PATH,
    PinCatalogError,
    check_inventory,
    file_sha256,
    hf_tree_entries,
    load_catalog,
    upsert_pin,
)

for _f in (sys.stdout, sys.stderr):
    if hasattr(_f, "reconfigure"):
        _f.reconfigure(encoding="utf-8", errors="replace")

OWNER_REPO_RE = r"^[\w.-]+/[\w.-]+$"  # never interpolate unvalidated strings into API URLs


def _hf_license(owner_repo: str) -> str | None:
    try:
        rep = requests.get(f"https://huggingface.co/api/models/{owner_repo}", timeout=30)
        if rep.status_code == 200:
            card = rep.json().get("cardData") or {}
            lic = card.get("license")
            return lic if isinstance(lic, str) else None
    except requests.RequestException:
        pass
    return None


def cmd_check(args) -> int:
    catalog = load_catalog(args.catalog)
    lines = check_inventory(catalog, group=args.group)
    for line in lines:
        print(line)
    return 1 if any("✗" in line for line in lines) else 0


def cmd_seed_repo(args) -> int:
    import re

    if not re.fullmatch(OWNER_REPO_RE, args.repo):
        print(f"✗ Invalid repo id: {args.repo!r}")
        return 1
    try:
        entries = [
            e for e in hf_tree_entries(args.repo, args.revision or "main", datasets=args.datasets)
            if e.get("lfs") and (not args.prefix or e.get("path", "").startswith(args.prefix))
        ]
    except (requests.RequestException, PinCatalogError) as e:
        print(f"✗ HF metadata lookup failed: {e}")
        return 1
    if not entries:
        print("✗ No LFS file matched (wrong repo, gated without token, or --prefix misses)")
        return 1
    license_tag = args.license or _hf_license(args.repo)
    revision = args.revision or "main"
    root = Path(args.root) if args.root else None
    root_files = {p.name: p for p in root.iterdir()} if root and root.is_dir() else {}
    seeded, skipped = 0, 0
    for e in entries:
        oid = e["lfs"].get("oid", "")
        size = e["lfs"].get("size")
        name = e["path"].rsplit("/", 1)[-1]
        if not (isinstance(oid, str) and len(oid) == 64) or not isinstance(size, int):
            skipped += 1
            continue
        key = f"{args.repo.replace('/', '--')}/{name}"
        entry = {
            "group": args.repo.rsplit("/", 1)[-1],
            "url": f"https://huggingface.co/{args.repo}/resolve/{revision}/{e['path']}",
            "bytes": size,
            "sha256": oid.lower(),
            "publisher": args.repo.rsplit("/", 1)[0],
            "revision": revision,
        }
        if license_tag:
            entry["license"] = license_tag
        if root_files:
            local = root_files.get(name)
            if local is not None:
                digest = file_sha256(str(local))
                if digest != entry["sha256"] or local.stat().st_size != size:
                    print(f"⚠️  {name}: LOCAL COPY DIFFERS from upstream — pin records upstream, review the local file")
                entry["path"] = str(local).replace("\\", "/")
        try:
            upsert_pin(args.catalog, key, entry)
            seeded += 1
        except PinCatalogError as exc:
            print(f"✗ {exc}")
            return 1
    print(f"✅ Seeded {seeded} pin(s) from {args.repo} → {args.catalog}"
          + (f" ({skipped} skipped)" if skipped else ""))
    return 0


def cmd_record(args) -> int:
    path = Path(args.file)
    if not path.is_file():
        print(f"✗ File not found: {path}")
        return 1
    entry = {
        "group": args.group or args.key.rsplit("/", 1)[0],
        "path": str(path.resolve()).replace("\\", "/"),
        "bytes": path.stat().st_size,
        "sha256": file_sha256(str(path)),
    }
    for field in ("url", "license", "publisher", "revision"):
        value = getattr(args, field, None)
        if value:
            entry[field] = value
    try:
        upsert_pin(args.catalog, args.key, entry)
    except PinCatalogError as exc:
        print(f"✗ {exc}")
        return 1
    print(f"✅ Pin recorded: {args.key} ({entry['bytes']} bytes, sha256 {entry['sha256'][:12]}…)")
    return 0


def cmd_import_pack(args) -> int:
    try:
        catalog = load_catalog(args.catalog)
    except PinCatalogError as exc:
        print(f"✗ {exc}")
        return 1
    pins = {
        key.rsplit("/", 1)[-1]: entry
        for key, entry in catalog["pins"].items()
        if key.startswith(args.prefix)
    }
    if not pins:
        print(f"✗ No pinned entry starts with {args.prefix!r}")
        return 1
    dest = args.dest
    try:
        import_pack(args.source, dest, pins,
                    manifest_extra={"catalog": args.catalog, "prefix": args.prefix})
    except PackError as exc:
        print(f"✗ {exc}")
        return 1
    statuses = verify_pack(dest)
    bad = {k: v for k, v in statuses.items() if v != "verified"}
    if bad:
        print(f"⚠️  Post-install re-verification issues: {bad}")
        return 1
    print(f"✅ Pack installed and re-verified: {dest} ({len(statuses)} file(s))")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--catalog", default=str(CATALOG_PATH), help="pin catalog JSON path")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="verify pinned local files (inventory doctor)")
    p.add_argument("--group", help="restrict to one group")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("seed-repo", help="pin every LFS file of a HF repo from API metadata")
    p.add_argument("repo", help="owner/name (or use --datasets for a dataset)")
    p.add_argument("--datasets", action="store_true", help="repo is a dataset")
    p.add_argument("--root", help="local dir holding same-named files to map + cross-check")
    p.add_argument("--prefix", help="only files whose repo path starts with this")
    p.add_argument("--license", help="license tag (default: HF model card)")
    p.add_argument("--revision", help="pinned revision (default: main)")
    p.set_defaults(func=cmd_seed_repo)

    p = sub.add_parser("record", help="record a pin for a local file")
    p.add_argument("key")
    p.add_argument("file")
    p.add_argument("--url")
    p.add_argument("--license")
    p.add_argument("--publisher")
    p.add_argument("--revision")
    p.add_argument("--group")
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("import-pack", help="verified multi-file install from the catalog")
    p.add_argument("source", help="staging dir holding the pinned files")
    p.add_argument("dest", help="final destination (must not exist)")
    p.add_argument("--prefix", required=True, help="catalog key prefix selecting the pack members")
    p.set_defaults(func=cmd_import_pack)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
