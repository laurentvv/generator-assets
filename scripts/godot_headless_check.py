#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Headless Godot verification harness for factory-produced game assets.

Pattern ported from Spiffy Asset Studio's tests/test_batch133_godot.py (MIT,
(c) 2026 JaySpiffy): validate that assets actually import and run in the target
engine, not just that files exist. Two phases:

  1. `godot --headless --import <project>` — publish .import sidecars;
  2. `godot --headless --script res://<probe>.gd --quit-after N` — run a probe
     script that must print a MARKER string (e.g. PROBE_COMPLETE).

A zero exit code alone is NOT success: the output is scanned for error words
("zero exit cannot hide errors" — the source repo self-tests this rule).

Usage:
    uv run python scripts/godot_headless_check.py --project <godot_project_dir>
    GODOT_BIN="C:/path/Godot_console.exe" uv run python scripts/godot_headless_check.py ...

Exit codes: 0 = verified • 1 = verification failed • 2 = Godot binary not found
(export GODOT_BIN or pass --godot; the editor build works, a console build is
preferred for clean stdout).
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Deliberately narrower than the source (which also fails on "warning"):
# Godot 4 emits benign INFO/WARNING lines on normal imports; warnings stay
# visible in the printed output but do not fail the check by default.
ERROR_PATTERN = re.compile(r"(?im)\b(SCRIPT ERROR|ERROR|Failed to load|Parse Error)\b")
PROBE_MARKER = "PROBE_COMPLETE"


def scan_for_errors(output: str) -> list[str]:
    """Returns the offending lines (zero exit cannot hide errors)."""
    return [line for line in output.splitlines() if ERROR_PATTERN.search(line)]


def run_checked(args: list[str], cwd: Path, runner=None) -> tuple[int, str]:
    """Runs one Godot invocation, returns (returncode, combined output)."""
    if runner is not None:
        return runner(args, cwd)
    proc = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout or "") + "\n" + (proc.stderr or "")


PROBE_GD = f"""extends SceneTree
func _initialize() -> void:
    print("{PROBE_MARKER}")
    quit(0)
"""


def verify_project(godot_bin: str, project_dir: Path, runner=None) -> tuple[bool, str]:
    """Full two-phase verification. Returns (ok, human-readable report)."""
    report: list[str] = []

    phase1_rc, phase1_out = run_checked([godot_bin, "--headless", "--import", "--path", str(project_dir)], project_dir, runner)
    phase1_errors = scan_for_errors(phase1_out)
    report.append(f"[import] rc={phase1_rc}, error_lines={len(phase1_errors)}")
    if phase1_rc != 0 or phase1_errors:
        report.extend(f"  {line}" for line in phase1_errors[:8])
        return False, "\n".join(report)

    with tempfile.TemporaryDirectory(prefix="godot_probe_") as tmp:
        probe_path = Path(tmp) / "probe.gd"
        probe_path.write_text(PROBE_GD, encoding="utf-8")
        rel = probe_path.name
        args = [
            godot_bin, "--headless", "--path", str(project_dir),
            "--script", f"res://{rel}", "--quit-after", "200",
        ]
        # The probe must live inside the project for res:// to resolve it.
        resident = project_dir / rel
        shutil.copyfile(probe_path, resident)
        try:
            phase2_rc, phase2_out = run_checked(args, project_dir, runner)
        finally:
            resident.unlink(missing_ok=True)
        phase2_errors = scan_for_errors(phase2_out)
        marker_ok = PROBE_MARKER in phase2_out
        report.append(f"[probe] rc={phase2_rc}, marker={marker_ok}, error_lines={len(phase2_errors)}")
        if phase2_rc != 0 or not marker_ok or phase2_errors:
            report.extend(f"  {line}" for line in (phase2_errors[:8] or [f"  missing {PROBE_MARKER} in output"]))
            return False, "\n".join(report)

    report.append("VERIFIED: import + probe clean")
    return True, "\n".join(report)


def main() -> int:
    ap = argparse.ArgumentParser(description="Headless Godot import+probe verification")
    ap.add_argument("--project", required=True, help="Path to the Godot project directory (project.godot's folder)")
    ap.add_argument("--godot", default=os.environ.get("GODOT_BIN") or shutil.which("godot"), help="Godot console binary (default: GODOT_BIN env or 'godot' on PATH)")
    args = ap.parse_args()

    if not args.godot or not Path(args.godot).is_file():
        print(f"Godot binary not found (set GODOT_BIN or --godot): {args.godot}")
        return 2
    project = Path(args.project).resolve()
    if not (project / "project.godot").is_file():
        print(f"Not a Godot project (no project.godot): {project}")
        return 1

    ok, report = verify_project(args.godot, project)
    print(report)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
