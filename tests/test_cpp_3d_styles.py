#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests of the cpp-3d-styles port (workflows.cpp_3d_styles).

Conventions: pure text/JSON fixtures on synthetic study trees, no engine
subprocess in pytest (the real extract -> port -> render -> verify chain is
validated by a separate real-path leg, per the repo validation policy).

The fixtures mirror the upstream extraction layout: run.sh, recipe.json,
tools/print_study.py, src/<take>/{build.sh,main.cpp} with the EXACT upstream
snippets the port patches (clang++ build line, ['bash','build.sh'] subprocess,
main() without the Windows binary-stdout guard).
"""

import json
from pathlib import Path

import pytest

from workflows.cpp_3d_styles import (
    _dest_libre,
    lire_id_etude,
    portage_windows,
    chercher_style,
)

GIT_BASH = r"C:\Program Files\Git\bin\bash.exe"

RUN_SH = "#!/bin/bash\nset -eu\ncd \"$(dirname \"$0\")\"\nexec python3 tools/print_study.py 126c \"$@\"\n"

PRINT_STUDY = (
    "import argparse, subprocess as sp\n"
    "sp.run(['bash','build.sh'],cwd=folder,env=env,check=True)\n"
    "sp.run(['clang++','-O3','-std=c++20'],check=True)\n"
)

BUILD_SH = (
    "#!/bin/bash\nset -eu\n"
    "g++_placeholder_unused\n"
    "clang++ -std=c++20 -O3 -fno-math-errno -ffp-contract=fast main.cpp -o \"$tmp/render\"\n"
    "mv -f \"$tmp/render\" render\n"
)

# Upstream library style: no _setmode guard, brace on the main() line.
MAIN_CPP = (
    '#include "blocks.hpp"\n'
    "#include <cstring>\n"
    "\n"
    "struct Asphalt{ float x; };\n"
    "int main(int argc,char **v){\n"
    " if(argc!=6)return 2;\n"
    " return 0;\n"
    "}\n"
)

# Upstream example style: already carries the guard — the port must not touch it.
MAIN_CPP_PORTE = (
    "#include <cstdio>\n"
    "#ifdef _WIN32\n"
    "#include <fcntl.h>\n"
    "#include <io.h>\n"
    "#endif\n"
    "int main(int argc,char** argv) {\n"
    "#ifdef _WIN32\n"
    "    _setmode(_fileno(stdout),_O_BINARY);\n"
    "#endif\n"
    "    return 0;\n"
    "}\n"
)


@pytest.fixture
def etude(tmp_path: Path) -> Path:
    """A synthetic extraction with the exact upstream snippets."""
    etude = tmp_path / "study-503"
    (etude / "tools").mkdir(parents=True)
    (etude / "src" / "126").mkdir(parents=True)
    (etude / "src" / "999").mkdir(parents=True)  # already-ported take
    (etude / "run.sh").write_text(RUN_SH, encoding="utf-8")
    (etude / "recipe.json").write_text(
        json.dumps({"id": "126c", "number": 503, "title": "Wet streets at night"}),
        encoding="utf-8",
    )
    (etude / "tools" / "print_study.py").write_text(PRINT_STUDY, encoding="utf-8")
    (etude / "src" / "126" / "build.sh").write_text(BUILD_SH, encoding="utf-8")
    (etude / "src" / "126" / "main.cpp").write_text(MAIN_CPP, encoding="utf-8")
    (etude / "src" / "999" / "main.cpp").write_text(MAIN_CPP_PORTE, encoding="utf-8")
    return etude


def test_portage_applique_les_4_patchs(etude: Path):
    appliques = portage_windows(etude, git_bash=GIT_BASH)
    assert len(appliques) == 5  # run.sh, print_study (bash + clang++), build.sh, main.cpp

    run_sh = (etude / "run.sh").read_text(encoding="utf-8")
    assert "python3" not in run_sh
    assert "exec python tools/print_study.py" in run_sh

    launcher = (etude / "tools" / "print_study.py").read_text(encoding="utf-8")
    assert f"[r'{GIT_BASH}','build.sh']" in launcher
    assert "'clang++'" not in launcher
    assert "'g++'" in launcher

    build = (etude / "src" / "126" / "build.sh").read_text(encoding="utf-8")
    assert "clang++" not in build
    assert build.startswith("#!/bin/bash")  # untouched elsewhere

    main = (etude / "src" / "126" / "main.cpp").read_text(encoding="utf-8")
    assert main.count("_setmode") == 1
    assert "#include <fcntl.h>" in main
    # Guard lands right after main()'s opening brace, before the body.
    lignes = main.splitlines()
    index_main = next(i for i, ligne in enumerate(lignes) if ligne.startswith("int main"))
    assert "_setmode" in lignes[index_main + 2]


def test_portage_est_idempotent(etude: Path):
    portage_windows(etude, git_bash=GIT_BASH)
    snapshot = {
        p: p.read_text(encoding="utf-8")
        for p in etude.rglob("*")
        if p.is_file() and p.suffix in {".sh", ".py", ".cpp"}
    }
    appliques = portage_windows(etude, git_bash=GIT_BASH)
    assert appliques == []  # nothing left to patch
    for chemin, texte in snapshot.items():
        assert chemin.read_text(encoding="utf-8") == texte


def test_portage_garde_les_sources_deja_portees(etude: Path):
    portage_windows(etude, git_bash=GIT_BASH)
    deja_porte = (etude / "src" / "999" / "main.cpp").read_text(encoding="utf-8")
    assert deja_porte == MAIN_CPP_PORTE  # not double-patched


def test_portage_main_sans_accolade_sur_la_ligne(tmp_path: Path):
    """main() with the brace on a FOLLOWING line still gets the guard."""
    etude = tmp_path / "study-7"
    (etude / "src" / "7").mkdir(parents=True)
    (etude / "src" / "7" / "main.cpp").write_text(
        "#include <cstdio>\n"
        "int main(int argc, char* argv[])\n"
        "{\n"
        "    return 0;\n"
        "}\n",
        encoding="utf-8",
    )
    portage_windows(etude, git_bash=GIT_BASH)
    lignes = (etude / "src" / "7" / "main.cpp").read_text(encoding="utf-8").splitlines()
    index_main = next(i for i, ligne in enumerate(lignes) if ligne.startswith("int main"))
    assert "{" in lignes[index_main + 1]
    assert "_setmode" in lignes[index_main + 3]  # after the standalone '{' line


def test_lire_id_etude(etude: Path):
    assert lire_id_etude(etude) == "126c"


def test_dest_libre_suffixe(tmp_path: Path):
    base = tmp_path / "study-503"
    assert _dest_libre(base) == base  # free: returned as-is
    base.mkdir()
    assert _dest_libre(base) == tmp_path / "study-503-2"
    (tmp_path / "study-503-2").mkdir()
    assert _dest_libre(base) == tmp_path / "study-503-3"


def test_chercher_style_parse_le_premier_match():
    class FakeRepo:
        pass

    sortie = (
        "#503  Wet streets at night - A headlamp pulls a broken column of gold.\n"
        "#341  Neon cyberpunk - Alternating pink and cyan reflections.\n"
    )
    import workflows.cpp_3d_styles as mod

    original = mod._lancer_styles
    mod._lancer_styles = lambda repo, arguments, timeout=120: sortie
    try:
        assert chercher_style(FakeRepo(), "rain soaked neon reflections") == 503
    finally:
        mod._lancer_styles = original
