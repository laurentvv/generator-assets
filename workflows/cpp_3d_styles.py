#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cpp-3d-styles procedural look clips (petergpt/cpp-3d-styles, MIT).

Renders a catalogue look as a self-contained film: 630 numbered styles, each a
6-second C++20 software-raytraced clip (1024x576 @ 24 fps, 144 frames) plus a
teachable recipe (Form / Surface / Light / Motion). No model, no weights, no
GPU: pure CPU rendering piped as rawvideo into FFmpeg (libx264 crf 15, bt709).
Upstream lives as a READ-ONLY clone (default D:\\GIT_EXT\\cpp-3d-styles,
env CPP_3D_STYLES_REPO); every render works on an extraction under
output/cpp_3d_styles/, the clone is never written.

Pipeline USER VALIDATED 2026-12-15 ("c magnifique" on style 503 — preview
frame 76 PNG and full 144-frame clip, MEMORY_BANK §1.79). Measured on this
machine: wet-enamel example 0.37 s/frame; style 503 full clip 1 min 49 s wall
(compile ~5 s + render + x264 crf 15 single-thread) via MSYS2 g++ 16.2.

Windows port pitfalls (all handled by portage_windows(), kept here because
upstream renders on Mac/Linux only):
- `clang++` is not installed: the sources compile clean with MSYS2 g++ 16.2
  (same flags: -std=c++20 -O3 -fno-math-errno -ffp-contract=fast);
- `python3` inside the extracted run.sh hits the Microsoft Store alias stub
  (Git Bash has only `python`);
- subprocess ['bash', 'build.sh'] from Windows Python resolves PATH order to
  C:\\Windows\\System32\\bash.exe = the WSL stub → the build runs INSIDE WSL
  and produces an ELF binary → WinError 193 on exec. Fix: absolute Git Bash
  path (env GIT_BASH_PATH);
- the library style main.cpp files write PPM to stdout WITHOUT the Windows
  binary-mode guard (_setmode _O_BINARY): text mode turns every \\n into
  \\r\\n and inflates the RGB byte count ("Incorrect RGB byte count"). The
  wet-enamel example has the guard, the 630 library styles do not.
"""

import json
import logging
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import (
    DEFAULT_CPP_3D_STYLES_REPO,
    DEFAULT_FFMPEG,
    DEFAULT_GIT_BASH,
    DEFAULT_OUTPUT_DIR,
)
from core.process import run_engine
from workflows.base import BaseWorkflow, WorkflowRegistry

SCRIPT_CHECK_CHARGE = Path(__file__).resolve().parent.parent / "scripts" / "check_charge_systeme.py"

# Fps of the whole catalogue (a recipe's timeline is 144 frames = 6 s @ 24).
FRAMES_PAR_STYLE = 144
FPS = 24
# Full-clip wall clock measured 109 s; slow days exist — 10x headroom.
TIMEOUT_RENDU_COMPLET = 1800.0
TIMEOUT_PREVIEW = 300.0
TIMEOUT_INDEX = 120.0

logger = logging.getLogger(__name__)


def _repo(repo_dir: Optional[str] = None) -> Path:
    """Locates the read-only upstream clone and its styles.py entry point."""
    racine = Path(repo_dir or DEFAULT_CPP_3D_STYLES_REPO)
    styles_py = racine / "styles.py"
    if not styles_py.is_file():
        raise FileNotFoundError(
            "cpp-3d-styles clone not found (looked for " f"{styles_py}). "
            "Clone it once: git clone --depth 1 https://github.com/petergpt/cpp-3d-styles "
            "into a read-only location, or set CPP_3D_STYLES_REPO."
        )
    return racine


def _lancer_styles(repo: Path, arguments: List[str], timeout: float = TIMEOUT_INDEX) -> str:
    """Runs the repository's own styles.py (stdlib-only) and returns stdout."""
    retour = run_engine(
        [sys.executable, str(repo / "styles.py"), *arguments],
        cwd=str(repo),
        check=True,
        timeout=timeout,
        etiquette="styles.py",
    )
    return retour.stdout or ""


def chercher_style(repo: Path, query: str) -> int:
    """Searches the catalogue and returns the number of the best match."""
    sortie = _lancer_styles(repo, ["find", query])
    match = re.search(r"#(\d+)", sortie)
    if not match:
        raise ValueError(f"No style matches the query '{query}' in the cpp-3d-styles catalogue.")
    return int(match.group(1))


def afficher_recette(repo: Path, number: int) -> str:
    """Returns the recipe text (Form / Surface / Light / Motion) of a style."""
    return _lancer_styles(repo, ["show", str(number)])


def extraire_style(repo: Path, number: int, dest: Path) -> Path:
    """Extracts an editable copy of a style build into dest (must be fresh)."""
    run_engine(
        [sys.executable, str(repo / "styles.py"), "extract", str(number), str(dest)],
        cwd=str(repo),
        check=True,
        timeout=TIMEOUT_INDEX,
        etiquette="styles.py extract",
    )
    return dest


def lire_id_etude(study_dir: Path) -> str:
    """Reads the stable study id (e.g. 503 -> '126c') from the extraction."""
    recette = json.loads((study_dir / "recipe.json").read_text(encoding="utf-8"))
    return str(recette["id"])


def portage_windows(study_dir: Path, git_bash: str = DEFAULT_GIT_BASH) -> List[str]:
    """Applies the Windows patches to an extracted study. Idempotent.

    Two upstream extraction layouts exist (both share the same structure):
    print_study.py (older takes) and render.py ("PORTABLE_STUDY_V2" — entry
    source studio.cpp instead of main.cpp, build.sh sometimes already g++).
    Returns the list of applied patches (one line each) for the run report.
    """
    appliques: List[str] = []

    # 1) run.sh: the Microsoft Store `python3` alias stub is not a real interpreter.
    run_sh = study_dir / "run.sh"
    if run_sh.is_file():
        texte = run_sh.read_text(encoding="utf-8")
        corrige = texte.replace("python3 ", "python ")
        if corrige != texte:
            run_sh.write_text(corrige, encoding="utf-8")
            appliques.append("run.sh: python3 -> python (Microsoft Store stub)")

    # 2) Python launchers (tools/print_study.py or tools/render.py): subprocess
    #    ['bash', ...] resolves the WSL stub through Windows PATH order and
    #    builds an ELF; pin the Git Bash PE. Same compiler swap for --solo.
    for launcher in sorted(study_dir.glob("tools/*.py")):
        texte = launcher.read_text(encoding="utf-8")
        corrige = texte.replace("['bash','build.sh']", f"[r'{git_bash}','build.sh']")
        if corrige != texte:
            appliques.append(
                f"{launcher.relative_to(study_dir)}: bash -> absolute Git Bash path (WSL stub trap)"
            )
        if "clang++" in corrige:
            corrige = corrige.replace("clang++", "g++")
            appliques.append(f"{launcher.relative_to(study_dir)}: clang++ -> g++ (--solo route)")
        if corrige != texte:
            launcher.write_text(corrige, encoding="utf-8")

    # 3) build.sh scripts: same compiler swap (clang++ is not installed; some
    #    upstream takes already ship g++ — the swap is a no-op there).
    for build in sorted(study_dir.glob("src/*/build.sh")):
        texte = build.read_text(encoding="utf-8")
        if "clang++" in texte:
            build.write_text(texte.replace("clang++", "g++"), encoding="utf-8")
            appliques.append(f"{build.relative_to(study_dir)}: clang++ -> g++")

    # 4) PPM goes to stdout: force binary mode on Windows (text mode turns
    #    every \n into \r\n and the renderer's byte count check fails).
    garde_includes = "#ifdef _WIN32\n#include <fcntl.h>\n#include <io.h>\n#endif\n"
    garde_main = "#ifdef _WIN32\n _setmode(_fileno(stdout),_O_BINARY);\n#endif\n"
    for source in sorted(study_dir.glob("src/*/*.cpp")):
        texte = source.read_text(encoding="utf-8")
        if "_setmode" in texte or "int main" not in texte:
            continue  # already ported, or a helper translation unit without main
        lignes = texte.splitlines(keepends=True)
        sortie: List[str] = []
        insere_include = False
        for ligne in lignes:
            sortie.append(ligne)
            if not insere_include and ligne.startswith("#include"):
                sortie.append(garde_includes)
                insere_include = True
        if not insere_include:
            sortie.insert(0, garde_includes)
        # Insert the setmode call right after main()'s opening brace.
        index_main = next(
            (i for i, ligne in enumerate(sortie) if re.match(r"\s*int\s+main\s*\(", ligne)), None
        )
        if index_main is not None:
            for i in range(index_main, min(index_main + 4, len(sortie))):
                if "{" in sortie[i]:
                    sortie.insert(i + 1, garde_main)
                    break
        source.write_text("".join(sortie), encoding="utf-8")
        appliques.append(f"{source.relative_to(study_dir)}: _setmode _O_BINARY guard (PPM CRLF trap)")

    return appliques


def trouver_lanceur(study_dir: Path) -> str:
    """Relative path of the study's Python launcher (layout-dependent)."""
    for nom in ("tools/print_study.py", "tools/render.py"):
        if (study_dir / nom).is_file():
            return nom
    raise FileNotFoundError(
        f"No tools/print_study.py or tools/render.py under {study_dir} — unknown extraction layout."
    )


def _ffprobe() -> str:
    """ffprobe resolution: beside the pinned ffmpeg, else PATH fallback."""
    voisin = Path(DEFAULT_FFMPEG).with_name("ffprobe.exe")
    return str(voisin) if voisin.exists() else "ffprobe"


def verifier_clip(mp4: Path, frames_attendues: int) -> int:
    """Checks the encoded frame count with ffprobe and returns it."""
    retour = run_engine(
        [
            _ffprobe(), "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=nb_frames", "-of", "default=nw=1:nk=1",
            str(mp4),
        ],
        check=True,
        timeout=60,
        etiquette="ffprobe frame count",
    )
    compte = int((retour.stdout or "0").strip())
    if compte != frames_attendues:
        raise RuntimeError(f"Incomplete film: {mp4} holds {compte} frames, expected {frames_attendues}.")
    return compte


def _dest_libre(base: Path) -> Path:
    """First non-existing study-<N>[-k] folder under the output root."""
    if not base.exists():
        return base
    suffixe = 2
    while (base.parent / f"{base.name}-{suffixe}").exists():
        suffixe += 1
    return base.parent / f"{base.name}-{suffixe}"


@WorkflowRegistry.register
class Cpp3DStylesWorkflow(BaseWorkflow):
    """Procedural look clip (cpp-3d-styles, CPU software raytracing)."""

    name = "cpp_3d_styles"
    description = (
        "Procedural 6-second look clip from the cpp-3d-styles catalogue "
        "(pure C++20 software raytracing, CPU-only, no model; libx264 bt709) — "
        "user-validated 2026-12-15 on style 503"
    )

    emoji = "🌧️"

    # CLI declarations (audit §2.2): --style-* namespace is exclusive to this
    # workflow (anti-duplicate rule). Width 1024 keeps the canonical
    # clips/<id>.mp4 output path; other widths land in the scratch folder.
    PARAMETRES: List[dict] = [
        dict(flags=("--style-number",), type=int, default=None,
             help="cpp-3d-styles catalogue number (e.g. 503). Without it, --style-query searches."),
        dict(flags=("--style-query",), default=None,
             help='Search the catalogue by look keywords, e.g. "rain soaked neon reflections" '
                  "(best match is used; description-only, keep the plot out of the query)."),
        dict(flags=("--style-width",), type=int, default=1024,
             help="Render width in px, multiple of 32 from 64 to 3840 (default 1024x576)."),
        dict(flags=("--style-preview",), default=None,
             help='Comma list of frame numbers to render as PNG stills (e.g. "76"). '
                  "Omit for the full 6-second clip (144 frames @ 24 fps)."),
    ]

    def _verifier_prerequis(self, repo: Path) -> None:
        if not (repo / "styles.py").is_file():
            raise FileNotFoundError(
                f"Missing styles.py in {repo} — the clone looks incomplete; re-clone upstream."
            )

    def run(self, params: Dict[str, Any]) -> Dict[str, Any]:
        repo = _repo(params.get("cpp_3d_styles_repo"))
        self._verifier_prerequis(repo)

        number = params.get("style_number")
        query = (params.get("style_query") or "").strip()
        if number is None and not query:
            raise ValueError(
                'Style expected: main.py -w cpp_3d_styles --style-number 503 '
                'or --style-query "rain soaked neon reflections"'
            )
        if number is None:
            number = chercher_style(repo, query)
            self.log(f"Query matched style #{number} in the catalogue.")
        number = int(number)

        largeur = int(params.get("style_width") or 1024)
        if largeur < 64 or largeur > 3840 or largeur % 32:
            raise ValueError("--style-width must be a multiple of 32 between 64 and 3840.")
        preview = (params.get("style_preview") or "").strip() or None
        if preview is not None and not re.fullmatch(r"\d+(,\d+)*", preview):
            raise ValueError('--style-preview expects frame numbers, e.g. "76" or "0,72,143".')

        # The recipe is the deliverable's documentation: print it before rendering.
        self.log(afficher_recette(repo, number).strip())

        # Absolute on purpose: the extract subprocess runs with cwd=repo and a
        # relative dest would create the study INSIDE the read-only clone.
        base_sortie = (Path(DEFAULT_OUTPUT_DIR) / "cpp_3d_styles" / f"study-{number}").resolve()
        study_dir = _dest_libre(base_sortie)
        extraire_style(repo, number, study_dir)
        style_id = lire_id_etude(study_dir)
        self.log(f"Study {style_id} extracted to {study_dir}")

        for patch in portage_windows(study_dir):
            self.log(f"Windows port: {patch}", emoji="🔧")
        lanceur = trouver_lanceur(study_dir)

        # Load pre-check (AGENTS.md rule: never launch heavy generation on a busy machine).
        if SCRIPT_CHECK_CHARGE.exists():
            self.log("System load pre-check (CPU/GPU/RAM/VRAM)...")
            retour = run_engine(
                [sys.executable, str(SCRIPT_CHECK_CHARGE)],
                capture=False, check=False, timeout=300, etiquette="load check",
            )
            if retour.returncode == 1:
                raise RuntimeError("Busy machine (check_charge_systeme exit 1) - wait for a free slot.")

        if preview:
            self.log(f"Preview render: frames {preview} at {largeur}px...")
            run_engine(
                [sys.executable, lanceur, style_id, "--preview", preview,
                 "--width", str(largeur)],
                cwd=str(study_dir),
                capture=False, check=True, timeout=TIMEOUT_PREVIEW,
                etiquette="cpp-3d-styles preview",
            )
            pngs = sorted((study_dir / "src").glob("*/scratch/*.png"), key=lambda p: p.stat().st_mtime)
            if not pngs:
                raise RuntimeError("Preview render produced no PNG under src/*/scratch/.")
            resultat = {
                "sortie": str(pngs[-1]),
                "previews": [str(p) for p in pngs],
                "study_dir": str(study_dir),
                "style_id": style_id,
            }
            self.log(f"Preview saved: {resultat['sortie']}", emoji="✅")
            return resultat

        self.log(f"Full clip render: {FRAMES_PAR_STYLE} frames @ {FPS} fps, {largeur}px (CPU)...")
        run_engine(
            [sys.executable, lanceur, style_id, "--width", str(largeur)],
            cwd=str(study_dir),
            capture=False, check=True, timeout=TIMEOUT_RENDU_COMPLET,
            etiquette="cpp-3d-styles render",
        )
        # Canonical path at the default width, scratch draft otherwise
        # (print_study routes clips/<id>.mp4 only for width == 1024).
        lettre = style_id[-1]
        mp4 = study_dir / "clips" / f"{style_id}.mp4"
        if not mp4.exists():
            mp4 = study_dir / "src" / style_id[:-1] / "scratch" / f"{lettre}-draft.mp4"
        if not mp4.exists():
            raise RuntimeError("Render finished but no MP4 was found under the study folder.")
        compte = verifier_clip(mp4, FRAMES_PAR_STYLE)

        resultat = {
            "sortie": str(mp4),
            "frames": compte,
            "largeur": largeur,
            "study_dir": str(study_dir),
            "style_id": style_id,
        }
        self.log(f"Clip saved: {mp4} ({compte} frames verified)", emoji="✅")
        return resultat
