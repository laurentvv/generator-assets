#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Share/leak audit: what would leave the machine if this tree were pushed or archived?

Read-only port of azakhary/humanoit's scripts/package-audit.mjs (MIT), scoped to
what this repository actually risks: model weights, tokens, personal paths and
blobs smuggled into "text" files. Never deletes anything; findings only.

Checks, per candidate file (git-tracked + untracked-not-ignored, via
`git ls-files -co --exclude-standard` — independent of personal git config):
1. tracked BUT gitignored (such files reappear in clones despite ignore rules
   — the .gitignore is NOT a share guarantee for already-committed files);
2. credential-looking paths (.env, tokens, key/cert files);
3. weight/archive extensions that must stay out of git (they live on C:/D:/E:);
4. binary content in a non-media file (NUL byte sniff), embedded base64 blobs,
   PEM private keys;
5. oversized files (> 64 MiB) that would bloat a clone;
6. full git history (all refs) containing forbidden paths — warning by default,
   exit-fatal with --history.

Usage:
  uv run python scripts/audit_share.py [--history]
Exit codes: 0 = clean, 1 = findings (or history findings with --history).
"""

import argparse
import hashlib
import os
import re
import subprocess
import sys

for _f in (sys.stdout, sys.stderr):
    if hasattr(_f, "reconfigure"):
        _f.reconfigure(encoding="utf-8", errors="replace")

# Weights / archives / certificates — must never enter git (models live on C:/D:/E:).
FORBIDDEN_EXTS = {
    ".gguf", ".safetensors", ".ckpt", ".pt", ".pth", ".onnx", ".bin", ".npz",
    ".npy", ".h5", ".pkl", ".zip", ".7z", ".rar", ".tar", ".gz", ".xz",
    ".pem", ".key", ".p12", ".pfx", ".crt",
}
# Reviewed binary media/docs that legitimately live in the tree: skipped by the
# NUL-byte and base64 sniff (they are binary by design), still size-checked.
MEDIA_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".bmp", ".tif", ".tiff",
    ".pdf", ".mp3", ".mp4", ".wav", ".ogg", ".flac", ".webm",
    ".glb", ".gltf", ".blend", ".ttf", ".otf", ".woff", ".woff2",
}
CREDENTIAL_PATH_RE = re.compile(
    r"(^|/)(\.env(\..*)?|.*token.*|.*secret.*|api[-_]?keys?(\..*)?|"
    r"credentials(\..*)?|service[-_]account.*|storagestate\.json)$",
    re.IGNORECASE,
)
PEM_RE = re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")
# Reviewed false positives: committed templates and tool-managed lockfiles.
ALLOWED_PATHS = {".env.example"}          # template, no secrets by convention
TEXT_SNIFF_EXEMPT = {"uv.lock", "package-lock.json", "poetry.lock", "Cargo.lock"}
BASE64_RUN_RE = re.compile(r"[A-Za-z0-9+/_-]{96,}")
SNIFF_CAP = 16 * 2**20    # content sniff stops here; bigger files are flagged oversized
OVERSIZE_LIMIT = 64 * 2**20
# sha256 pins of blobs deliberately reviewed and allowed (humanoit "retired/pinned
# hashes" pattern). Empty by default: a finding can be silenced ONLY here, with
# the digest and a reason, never by loosening a rule.
PINNED_SHA256: set[str] = set()


def log(msg: str):
    print(msg, flush=True)


def git_list(subcommand: str, args: list[str]) -> list[str] | None:
    """Run a git listing subcommand (-z) and return the path list, or None on failure."""
    try:
        out = subprocess.run(["git", subcommand, "-z", *args],
                             capture_output=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        log(f"⚠️  git {subcommand} {args} failed ({e})")
        return None
    return [p for p in out.decode("utf-8", "replace").split("\0") if p]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def inspect_file(name: str, findings: set[str]):
    """Run every static check on one candidate file. `name` is the git path."""
    posix = name.replace("\\", "/")
    if posix in ALLOWED_PATHS or os.path.basename(posix) in ALLOWED_PATHS:
        return
    ext = os.path.splitext(name)[1].lower()
    if CREDENTIAL_PATH_RE.search(name.replace("\\", "/")):
        findings.add(f"Credential-looking path: {name}")
    if ext in FORBIDDEN_EXTS:
        findings.add(f"Forbidden weight/archive/cert extension ({ext}): {name}")
    if not os.path.isfile(name):
        return  # broken symlink or vanished mid-audit — the path findings stand
    size = os.lstat(name).st_size
    if size > OVERSIZE_LIMIT:
        findings.add(f"Oversized file ({size / 2**20:.1f} MiB > 64): {name}")
    if ext in MEDIA_EXTS or ext in FORBIDDEN_EXTS or size > SNIFF_CAP:
        return
    if os.path.basename(name) in TEXT_SNIFF_EXEMPT:
        return
    with open(name, "rb") as f:
        data = f.read(SNIFF_CAP)
    if b"\x00" in data:
        findings.add(f"Unreviewed binary content (NUL byte): {name}")
        return
    text = data.decode("utf-8", "replace")
    if PEM_RE.search(text):
        findings.add(f"Private key material (PEM): {name}")
    runs = BASE64_RUN_RE.findall(text)
    if any(len(r) >= 2048 for r in runs) or sum(map(len, runs)) > 8192:
        findings.add(f"Embedded base64 blob ({sum(map(len, runs))} chars): {name}")
    if PINNED_SHA256:
        digest = sha256_file(name)
        if digest in PINNED_SHA256:
            findings.add(f"Pinned private content (sha256 {digest[:12]}…): {name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Share/leak audit before push or archive.")
    parser.add_argument("--history", action="store_true",
                        help="make git-history findings exit-fatal (default: warning)")
    args = parser.parse_args()

    findings: set[str] = set()

    candidates = git_list("ls-files", ["-co", "--exclude-standard"])
    if candidates is None:
        findings.add("git unavailable — file enumeration incomplete, audit void")
        candidates = [os.path.join(root, f) for root, _dirs, files in os.walk(".") for f in files]
    log(f"🔍 {len(candidates)} candidate file(s) (tracked + untracked-not-ignored)")

    tracked_ignored = git_list("ls-files", ["-i", "-c", "--exclude-standard"])
    if tracked_ignored:
        for name in tracked_ignored:
            findings.add(f"Tracked but gitignored (still ships in clones): {name}")

    for name in candidates:
        inspect_file(name, findings)

    history = git_list("log", ["--all", "--no-renames", "--format=", "--name-only"])
    history_hits: set[str] = set()
    if history:
        for name in history:
            slash = name.replace("\\", "/")
            if slash in ALLOWED_PATHS or os.path.basename(slash) in ALLOWED_PATHS:
                continue
            ext = os.path.splitext(slash)[1].lower()
            if CREDENTIAL_PATH_RE.search(slash) or ext in FORBIDDEN_EXTS:
                history_hits.add(name)
        if history_hits:
            tag = "FINDING" if args.history else "warning"
            log(f"\n📜 {tag}: git history contains {len(history_hits)} forbidden path(s) "
                f"(do not publish this history as-is):")
            for name in sorted(history_hits):
                log(f"   {name}")

    if findings:
        log(f"\n❌ Package audit failed — {len(findings)} finding(s):")
        for item in sorted(findings):
            log(f"   {item}")
        return 1
    if history_hits and not args.history:
        log("\n⚠️  No working-tree findings; history warnings above (pass --history to make them fatal).")
    log("\n✅ No leak findings. This checks files and paths only — provenance/rights of new "
        "assets still need separate review (audit cannot establish rights).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
