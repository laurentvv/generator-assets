#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests of core/import_pack.py: verified multi-file install (never overwrite).

Real files in tmp_path only (no mock, no network, no model).
"""

import hashlib

import pytest

from core.import_pack import (
    MANIFEST_NAME,
    PackError,
    PackExistsError,
    import_pack,
    read_pack_manifest,
    verify_pack,
)


def pin_of(path):
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


@pytest.fixture
def source(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "model-a.gguf").write_bytes(b"A" * 4096)
    (src / "model-b.gguf").write_bytes(b"B" * 2048)
    return src


def pins_for(source, names=("model-a.gguf", "model-b.gguf")):
    return {n: pin_of(source / n) for n in names}


def test_import_happy_path_manifest_en_dernier(tmp_path, source):
    dest = tmp_path / "dest"
    import_pack(str(source), str(dest), pins_for(source),
                manifest_extra={"group": "test"})
    assert (dest / "model-a.gguf").read_bytes() == b"A" * 4096
    manifest = read_pack_manifest(str(dest))
    assert manifest["format"] == "generator-assets-import-pack-1"
    assert manifest["group"] == "test"
    assert set(verify_pack(str(dest)).values()) == {"verified"}
    assert not list(tmp_path.glob(".stage-*"))  # stage dir renamed away, not left behind


def test_refuse_destination_existante_sans_y_toucher(tmp_path, source):
    dest = tmp_path / "dest"
    dest.mkdir()
    (dest / "sentinel.txt").write_text("keep me")
    with pytest.raises(PackExistsError):
        import_pack(str(source), str(dest), pins_for(source))
    assert (dest / "sentinel.txt").exists()
    assert not (dest / MANIFEST_NAME).exists()


def test_membre_corrompu_n_installe_rien(tmp_path, source):
    pins = pins_for(source)                      # pinned from the GOOD content
    (source / "model-b.gguf").write_bytes(b"X" * 2048)  # tampered AFTER pinning
    dest = tmp_path / "dest"
    with pytest.raises(PackError, match="SHA-256 MISMATCH"):
        import_pack(str(source), str(dest), pins)
    assert not dest.exists()
    assert not list(tmp_path.glob(".stage-*"))  # cleanup ran


def test_taille_fausse_n_installe_rien(tmp_path, source):
    pins = pins_for(source)
    pins["model-a.gguf"]["bytes"] = 999
    dest = tmp_path / "dest"
    with pytest.raises(PackError, match="SIZE MISMATCH"):
        import_pack(str(source), str(dest), pins)
    assert not dest.exists()


def test_fichiers_surplus_refuses(tmp_path, source):
    (source / "unexpected.txt").write_text("hello")
    dest = tmp_path / "dest"
    with pytest.raises(PackError, match="extra file"):
        import_pack(str(source), str(dest), pins_for(source))
    # explicit opt-in lets it through
    import_pack(str(source), str(dest), pins_for(source), allow_extra_files=True)
    assert dest.exists()


def test_nom_de_pin_traverse_interdit(tmp_path, source):
    dest = tmp_path / "dest"
    pins = {"../escape.gguf": pins_for(source)["model-a.gguf"]}
    (source.parent / "escape.gguf").write_bytes(b"A" * 4096)
    with pytest.raises(PackError, match="bare filename"):
        import_pack(str(source), str(dest), pins)
