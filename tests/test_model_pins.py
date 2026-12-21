#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests of core/model_pins.py: pin catalog schema, pair matching, verify gate.

Real files in tmp_path only (no mock, no network).
"""

import json

import pytest

from core.model_pins import (
    FORMAT_TAG,
    PinCatalogError,
    file_versions,
    gate_release_asset,
    load_catalog,
    matches_hash,
    upsert_pin,
    verify_file,
)

PIN = {"group": "g", "path": "C:/nowhere/model.gguf", "bytes": 100,
       "sha256": "a" * 64, "url": "https://huggingface.co/o/r/resolve/main/m.gguf"}


def write_catalog(tmp_path, pins):
    path = tmp_path / "pins.json"
    path.write_text(json.dumps({"format": FORMAT_TAG, "pins": pins}, indent=2), encoding="utf-8")
    return path


def make_file(tmp_path, name, size=100, fill=b"x"):
    p = tmp_path / name
    p.write_bytes(fill * size)
    return str(p)


def test_load_catalog_valide_pins(tmp_path):
    path = write_catalog(tmp_path, {"o/model.gguf": PIN})
    data = load_catalog(path)
    assert data["pins"]["o/model.gguf"]["bytes"] == 100


@pytest.mark.parametrize("mutation", [
    {"sha256": "not-hex"},            # digest shape
    {"bytes": 0},                     # zero size
    {"bytes": "100"},                 # string size
    {"url": "http://insecure/x"},     # non-https
    {"url": "https://u:p@host/x"},    # embedded credentials
])
def test_load_catalog_rejete_schema_invalide(tmp_path, mutation):
    bad = {**PIN, **mutation}
    path = write_catalog(tmp_path, {"o/model.gguf": bad})
    with pytest.raises(PinCatalogError):
        load_catalog(path)


def test_load_catalog_rejete_cle_traversée_et_format(tmp_path):
    with pytest.raises(PinCatalogError):
        load_catalog(write_catalog(tmp_path, {"../escape.gguf": PIN}))
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"format": "other-1", "pins": {"a": PIN}}), encoding="utf-8")
    with pytest.raises(PinCatalogError):
        load_catalog(path)


def test_matches_hash_exige_la_paire_bytes_sha(tmp_path):
    main = {**PIN, "previous": [{"bytes": 50, "sha256": "b" * 64}]}
    assert matches_hash(main, 100, "a" * 64)          # main version
    assert matches_hash(main, 50, "b" * 64)           # previous version
    assert not matches_hash(main, 50, "a" * 64)       # size of prev + hash of main: REJECTED
    assert not matches_hash(main, 100, "b" * 64)      # size of main + hash of prev: REJECTED
    assert file_versions(main) == [main, main["previous"][0]]


def test_verify_file_tous_statuts(tmp_path):
    real = make_file(tmp_path, "real.gguf")
    import hashlib
    digest = hashlib.sha256(open(real, "rb").read()).hexdigest()
    entry = {**PIN, "path": real, "bytes": 100, "sha256": digest,
             "previous": [{"bytes": 100, "sha256": "b" * 64}]}
    assert verify_file(real, entry) == "verified"
    assert verify_file(str(tmp_path / "absent.gguf"), entry) == "missing"

    old = make_file(tmp_path, "old.gguf", size=60, fill=b"y")
    old_entry = {**entry, "bytes": 100, "sha256": "c" * 64,
                 "previous": [{"bytes": 60, "sha256": hashlib.sha256(b"y" * 60).hexdigest()}]}
    assert verify_file(old, old_entry) == "verified"  # accepted older revision via previous[]

    corrupted = make_file(tmp_path, "corrupt.gguf", size=100, fill=b"z")
    assert verify_file(corrupted, entry) == "hash_mismatch"


def test_upsert_pin_atomique_et_rechargeable(tmp_path):
    path = tmp_path / "catalog" / "pins.json"
    upsert_pin(path, "o/model.gguf", PIN)
    upsert_pin(path, "o/other.gguf", {**PIN, "sha256": "b" * 64})
    data = load_catalog(path)
    assert set(data["pins"]) == {"o/model.gguf", "o/other.gguf"}
    assert not list(path.parent.glob("*.tmp"))  # no temp leftovers


def test_gate_release_asset_echec_ferme_sur_mismatch(tmp_path):
    real = make_file(tmp_path, "asset.zip", size=1000)
    import hashlib
    digest = hashlib.sha256(open(real, "rb").read()).hexdigest()
    catalog = write_catalog(tmp_path, {"repo/asset.zip": {
        "group": "repo", "bytes": 999, "sha256": digest}})
    ok, msg = gate_release_asset("repo", "asset.zip", real, catalog_path=catalog)
    assert not ok and "SIZE_MISMATCH" in msg


def test_gate_release_asset_enregistre_pin_absent(tmp_path):
    real = make_file(tmp_path, "asset.zip", size=1000)
    catalog = tmp_path / "new-pins.json"
    ok, msg = gate_release_asset("repo", "asset.zip", real, record=True, catalog_path=catalog)
    assert ok and "recorded" in msg
    import hashlib
    data = load_catalog(catalog)
    assert data["pins"]["repo/asset.zip"]["sha256"] == hashlib.sha256(b"x" * 1000).hexdigest()
