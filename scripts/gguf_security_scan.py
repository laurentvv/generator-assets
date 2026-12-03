"""GGUF security scan across the local model park, with a hash-keyed tracking file.

Every GGUF newly downloaded or staged (C: or D:) must be scanned BEFORE its first
run (AGENTS.md section 7 invariant, adopted 2026-12-01 from the gguf-radar
evaluation). This script automates the pass over the whole park and keeps a
persistent tracking file so a file is never scanned twice:

- fast skip: an entry is skipped when path + size + mtime are unchanged (no
  re-hash, no re-scan — the common case for the stable park);
- hash identity: replaced files (new mtime) are re-HASHED but a sha256 already
  known reuses the recorded verdict instead of re-scanning (covers re-downloads
  and C:/D: copies of the same bytes).

The scanner is gguf-radar (uv tool, MIT, zero PyTorch): a static YARA scan that
never executes the model — it detects executables appended after the weights
(overlay) and poisoned chat templates. YARA signatures are an additive filter,
not a safety verdict: SUSPICIOUS = manual review, MALICIOUS = never run.

Usage:
    uv run python scripts/gguf_security_scan.py                    # default roots
    uv run python scripts/gguf_security_scan.py --root E:\\SomeDir  # extra/other roots
    uv run python scripts/gguf_security_scan.py --rescan           # re-scan everything (e.g. after a gguf-radar update)
    uv run python scripts/gguf_security_scan.py --prune            # also drop entries whose file no longer exists

Return codes: 0 = park clean • 2 = at least one SUSPICIOUS or MALICIOUS file
(park-wide, existing files only — wins over error exit) • 1 = one or more files
left WITHOUT a verdict (stat/hash/scan failure or a scanner ERROR verdict).
Only CLEAN/SUSPICIOUS/MALICIOUS verdicts are cached: files without a verdict
are re-attempted on every run (a scanner update may lift the failure).
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_ROOTS = [r"C:\Modeles_LLM", r"D:\Modeles_LLM"]
DEFAULT_OUT = Path("output/veille/gguf_security_scans.json")
DEFAULT_TOOL = "gguf-radar"
CHUNK_SIZE = 4 * 1024 * 1024
SCAN_TIMEOUT_S = 300
TRACKING_VERSION = 1
# Only these scanner verdicts are cacheable: anything else (scanner ERROR,
# missing verdict) leaves the file un-verdicted and re-attempted next run.
VALID_VERDICTS = ("CLEAN", "SUSPICIOUS", "MALICIOUS")
# Record fields snapshotted into the hash index (immutable reuse source).
SCAN_FIELDS = ("verdict", "architecture", "overlay_bytes", "template_risk_score",
               "anomalies", "template_findings", "scan_error", "tool_version")

# Force stdout/stderr to UTF-8 (same rationale as check_charge_systeme.py:
# captured/redirected output falls back to cp1252 and the emoji/status markers
# crash the script before its first print).
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def load_tracking(out_path: Path) -> dict:
    if out_path.exists():
        with out_path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    return {"version": TRACKING_VERSION, "entries": {}}


def save_tracking(out_path: Path, tracking: dict) -> None:
    """Atomic save (temp file + replace) so a crash keeps the last full state."""
    tracking["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as handle:
        json.dump(tracking, handle, indent=2, ensure_ascii=False)
    os.replace(tmp_path, out_path)


def find_gguf_files(roots: list[Path]) -> list[Path]:
    found: list[Path] = []
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
            for name in filenames:
                if name.lower().endswith(".gguf"):
                    found.append(Path(dirpath) / name)
    return sorted(found)


def scan_file(tool: str, path: Path) -> dict:
    """Run gguf-radar on one file and return its per-file JSON record."""
    proc = subprocess.run(
        [tool, "scan", "--json", "-", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=SCAN_TIMEOUT_S,
    )
    report = json.loads(proc.stdout)
    results = report.get("results", [])
    if not results:
        raise ValueError(f"gguf-radar returned no result for {path}")
    files = results[0].get("files", [])
    file_record = next((f for f in files if f.get("target") == str(path)), files[0] if files else {})
    return {
        "verdict": results[0].get("verdict", "ERROR"),
        "tool_version": report.get("version", "unknown"),
        "architecture": file_record.get("architecture"),
        "file_size": file_record.get("file_size"),
        "overlay_bytes": file_record.get("overlay_bytes"),
        "template_risk_score": file_record.get("template_risk_score"),
        "anomalies": file_record.get("anomalies", []),
        "template_findings": file_record.get("template_findings", []),
        "scan_error": file_record.get("error"),
    }


def make_record(path: Path, size: int, mtime: float, sha256: str, scan: dict, reused_from: str | None) -> dict:
    return {
        "path": str(path),
        "size": size,
        "mtime": mtime,
        "sha256": sha256,
        "verdict": scan["verdict"],
        "architecture": scan["architecture"],
        "overlay_bytes": scan["overlay_bytes"],
        "template_risk_score": scan["template_risk_score"],
        "anomalies": scan["anomalies"],
        "template_findings": scan["template_findings"],
        "scan_error": scan["scan_error"],
        "tool_version": scan["tool_version"],
        "scanned_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reused_from_sha256": reused_from,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan the local GGUF park with gguf-radar (hash-keyed tracking).")
    parser.add_argument("--root", action="append", default=None, help="model root to scan (repeatable; default: C:\\Modeles_LLM + D:\\Modeles_LLM)")
    parser.add_argument("--out", default=None, help=f"tracking file (default: {DEFAULT_OUT})")
    parser.add_argument("--tool", default=DEFAULT_TOOL, help=f"scanner command (default: {DEFAULT_TOOL})")
    parser.add_argument("--rescan", action="store_true", help="ignore recorded verdicts and re-scan every file")
    parser.add_argument("--prune", action="store_true", help="drop tracking entries whose file no longer exists")
    args = parser.parse_args()

    tool_path = shutil.which(args.tool)
    if tool_path is None:
        print(f"⛔ Scanner '{args.tool}' not found on PATH — install it with: uv tool install gguf-radar")
        return 1

    roots = [Path(r) for r in (args.root or DEFAULT_ROOTS)]
    missing_roots = [r for r in roots if not r.is_dir()]
    roots = [r for r in roots if r.is_dir()]
    if not roots:
        print(f"⛔ No existing root among: {missing_roots}")
        return 1

    repo_root = Path(__file__).resolve().parents[1]
    out_path = Path(args.out) if args.out else repo_root / DEFAULT_OUT

    files = find_gguf_files(roots)
    if not files:
        print(f"✅ No .gguf file under: {', '.join(str(r) for r in roots)}")
        return 0

    tracking = load_tracking(out_path)
    entries: dict = tracking.setdefault("entries", {})

    # Hash index over existing entries: sha256 -> (path, immutable scan snapshot),
    # so an in-place replacement of the source file can never leak its NEW verdict
    # to another file still holding the OLD bytes.
    hash_index: dict[str, tuple[str, dict]] = {}
    for rec_path, rec in entries.items():
        if rec.get("verdict") in VALID_VERDICTS and rec.get("sha256") and rec["sha256"] not in hash_index:
            hash_index[rec["sha256"]] = (rec_path, {key: rec.get(key) for key in SCAN_FIELDS})

    counts = {"skipped": 0, "scanned": 0, "reused": 0, "errors": 0}
    started = datetime.now()
    print(f"🔍 {len(files)} GGUF file(s) under {', '.join(str(r) for r in roots)}")
    print(f"   tracking: {out_path} ({len(entries)} entries){'  [RESCAN]' if args.rescan else ''}")

    for index, path in enumerate(files, start=1):
        try:
            stat = path.stat()
        except OSError as exc:
            print(f"  [{index}/{len(files)}] ⚠️ stat failed {path}: {exc}")
            counts["errors"] += 1
            continue
        size, mtime = stat.st_size, stat.st_mtime
        label = f"  [{index}/{len(files)}]"

        record = entries.get(str(path))
        if (
            not args.rescan
            and record
            and record.get("verdict") in VALID_VERDICTS
            and record.get("size") == size
            and record.get("mtime") == mtime
        ):
            counts["skipped"] += 1
            continue

        print(f"{label} hashing {path.name} ({size / (1 << 30):.2f} GiB)…", flush=True)
        try:
            digest = sha256_file(path)
        except OSError as exc:
            print(f"{label} ⚠️ hash failed {path}: {exc}")
            counts["errors"] += 1
            continue

        source = hash_index.get(digest)
        if not args.rescan and source:
            source_path, scan = source
            record = make_record(path, size, mtime, digest, scan, reused_from=digest)
            counts["reused"] += 1
            marker = "♻️"
        else:
            try:
                scan = scan_file(tool_path, path)
            except (subprocess.SubprocessError, ValueError, json.JSONDecodeError, KeyError) as exc:
                print(f"{label} ⚠️ scan failed {path}: {exc}")
                counts["errors"] += 1
                continue
            if scan["verdict"] not in VALID_VERDICTS:
                detail = f": {scan['scan_error']}" if scan.get("scan_error") else ""
                print(f"{label} ❓ {scan['verdict']:<10} {path.name}{detail} — no verdict cached, re-attempted next run")
                counts["errors"] += 1
                continue
            record = make_record(path, size, mtime, digest, scan, reused_from=None)
            counts["scanned"] += 1
            marker = {"CLEAN": "✅", "SUSPICIOUS": "⚠️", "MALICIOUS": "⛔"}.get(record["verdict"], "✅")

        entries[str(path)] = record
        if digest not in hash_index:
            hash_index[digest] = (str(path), {key: record.get(key) for key in SCAN_FIELDS})
        save_tracking(out_path, tracking)

        extras = []
        if record.get("architecture"):
            extras.append(f"arch={record['architecture']}")
        if record.get("overlay_bytes"):
            extras.append(f"overlay={record['overlay_bytes']}B")
        if record.get("template_risk_score"):
            extras.append(f"template_risk={record['template_risk_score']}")
        if record.get("reused_from_sha256"):
            extras.append("sha256 unchanged (same content, verdict kept)"
                          if source_path == str(path) else f"sha256 same as {source_path}")
        suffix = f" ({', '.join(extras)})" if extras else ""
        print(f"{label} {marker} {record['verdict']:<10} {path.name}{suffix}")

    if args.prune:
        missing = [p for p in entries if not Path(p).exists()]
        for p in missing:
            del entries[p]
        if missing:
            save_tracking(out_path, tracking)
        print(f"🧹 pruned {len(missing)} stale entries")

    bad = sorted(
        ((rec_path, rec) for rec_path, rec in entries.items()
         if rec.get("verdict") in ("SUSPICIOUS", "MALICIOUS") and Path(rec_path).exists()),
        key=lambda item: item[1]["verdict"],
    )
    unverdicted = sorted(
        rec_path for rec_path, rec in entries.items()
        if rec.get("verdict") not in VALID_VERDICTS and Path(rec_path).exists()
    )
    elapsed = datetime.now() - started
    print(
        f"\n📊 {len(files)} file(s): {counts['skipped']} skipped (unchanged)"
        f" · {counts['scanned']} scanned · {counts['reused']} reused by sha256"
        f" · {counts['errors']} without verdict — {elapsed}"
    )
    print(f"   tracking: {out_path}")

    if bad:
        print(f"\n⛔⚠️ {len(bad)} NON-CLEAN verdict(s) park-wide:")
        for rec_path, rec in bad:
            print(f"   {rec['verdict']:<10} {rec_path}")
            if rec.get("anomalies"):
                print(f"              anomalies: {rec['anomalies']}")
            if rec.get("template_findings"):
                print(f"              template: {rec['template_findings']}")
        return 2
    if counts["errors"]:
        print(f"\n⚠️ {counts['errors']} file(s) left WITHOUT a verdict:")
        for rec_path in unverdicted:
            rec = entries[rec_path]
            detail = f" ({rec['scan_error']})" if rec.get("scan_error") else ""
            print(f"   {rec_path}{detail}")
        print("   A scanner update may lift these — they are re-attempted on every run.")
        return 1
    print("✅ Park clean (every existing file has a CLEAN verdict)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
