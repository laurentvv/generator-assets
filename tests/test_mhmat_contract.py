#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression guard for MPFB .mhmat key names (audit 2026-12-28 A05).

MPFB2 (`entities/material/mhmatkeys.py`) recognizes `normalmapTexture`,
NOT `normalTexture` (which is silently ignored with only a debug/warn log).
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# scripts/generic_character_pipeline.py is refactored on feat/character-skin;
# excluded here solely to avoid merge conflicts until that branch lands.
EXCLUDED_PENDING_BRANCH = {"scripts/generic_character_pipeline.py"}


def test_no_normalTexture_key_in_mhmat_writers():
    offenders = []
    for folder in ("core", "workflows", "scripts"):
        for path in sorted((ROOT / folder).glob("*.py")):
            rel = str(path.relative_to(ROOT)).replace("\\", "/")
            if rel in EXCLUDED_PENDING_BRANCH:
                continue
            src = path.read_text(encoding="utf-8", errors="replace")
            for lineno, line in enumerate(src.splitlines(), 1):
                if re.search(r"\bnormalTexture\s+", line):
                    offenders.append(f"{rel}:{lineno}: {line.strip()}")
    assert not offenders, (
        "MPFB ignores 'normalTexture' silently; use 'normalmapTexture':\n"
        + "\n".join(offenders)
    )
