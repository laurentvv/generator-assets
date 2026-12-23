#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Execution of external engines (sd-cli, Blender, ESRGAN…) via a single helper.

Centralizes what used to be scattered across bare `subprocess.run` calls (audit §2.4):
command logging, systematic timeout, typed error carrying the
return code and the tail of stderr instead of a mute `CalledProcessError`.
"""

import logging
import subprocess
from pathlib import Path
from typing import List, Optional, Union

logger = logging.getLogger(__name__)

_QUEUE_ERREUR = 800  # characters of stderr included in an EngineError


class EngineError(RuntimeError):
    """Failure of an external engine (return code ≠ 0 or timeout)."""

    def __init__(self, message: str, commande: List[str], code: int, stderr_fin: str = ""):
        super().__init__(message)
        self.commande = commande
        self.code = code
        self.stderr_fin = stderr_fin


def _en_texte(sortie: Union[str, bytes, None]) -> str:
    """TimeoutExpired carries str or bytes depending on the platform."""
    return sortie.decode("utf-8", errors="replace") if isinstance(sortie, bytes) else sortie or ""


def _journaliser(log_path: Optional[str], affichage: str, stdout: str, stderr: str) -> None:
    """Appends one engine run to `log_path` (no-op without a path)."""
    if not log_path:
        return
    chemin_log = Path(log_path)
    chemin_log.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin_log, "a", encoding="utf-8") as f:
        f.write(f"$ {affichage}\n--- stdout ---\n{stdout}\n--- stderr ---\n{stderr}\n")


def run_engine(
    commande: List[str],
    *,
    timeout: Optional[float] = None,
    log_path: Optional[str] = None,
    check: bool = True,
    capture: bool = True,
    cwd: Optional[str] = None,
    etiquette: str = "moteur",
    entree_stdin: Optional[str] = None,
) -> subprocess.CompletedProcess:
    """Runs an external engine and centralizes error handling.

    - logs the command to the console (traceability of engine calls);
    - `timeout`: fails the call beyond the deadline — a hung engine no
      longer blocks the CLI forever. Size per call from the MEMORY_BANK
      duration landmarks (never "just tight enough": slow days exist);
    - `capture=True` (default): stdout/stderr captured, returned in the
      CompletedProcess and appended to `log_path` if provided; the tail of stderr
      feeds `EngineError.stderr_fin`;
    - `capture=False`: output left live on the console (long jobs where
      progress matters) — EngineError will then carry only the code;
    - `entree_stdin`: text piped to the engine's stdin (engines reading
      their payload from stdin, e.g. qwentts.cpp's qwen-tts);
    - `check=True` (default): raises EngineError if return code ≠ 0.
    """
    affichage = subprocess.list2cmdline(commande)
    logger.info("▶️ [%s] %s", etiquette, affichage)
    if timeout is None:
        logger.warning("⚠️ [%s] execution WITHOUT timeout — reserve for mastered cases", etiquette)

    try:
        resultat = subprocess.run(
            commande,
            capture_output=capture,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            cwd=cwd,
            input=entree_stdin,
        )
    except subprocess.TimeoutExpired as e:
        stderr_fin = _en_texte(e.stderr)
        _journaliser(log_path, affichage, _en_texte(e.stdout), f"{stderr_fin}\n[timeout after {timeout:.0f} s]")
        raise EngineError(
            f"[{etiquette}] timeout after {timeout:.0f} s: {affichage}",
            commande, -1, stderr_fin[-_QUEUE_ERREUR:],
        ) from e

    _journaliser(log_path, affichage, resultat.stdout or "", resultat.stderr or "")

    if check and resultat.returncode != 0:
        stderr_fin = (resultat.stderr or "")[-_QUEUE_ERREUR:]
        raise EngineError(
            f"[{etiquette}] return code {resultat.returncode}: {affichage}"
            + (f"\n--- stderr tail ---\n{stderr_fin}" if stderr_fin else ""),
            commande, resultat.returncode, stderr_fin,
        )
    return resultat
