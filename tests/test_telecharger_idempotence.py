#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests of the downloader idempotence guard (telecharger_gros_fichier_parallele).

Fully offline: taille_totale is monkeypatched to a sentinel, so any attempt to
reach the network fails the test instead of dialing out.
"""

import hashlib
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "telecharger_gros_fichier_parallele.py"


def load_module():
    spec = importlib.util.spec_from_file_location("dl_parallele", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_skip_quand_dest_existe_et_verifie_le_pin(tmp_path, monkeypatch):
    m = load_module()
    dest = tmp_path / "model.gguf"
    dest.write_bytes(b"pinned-bytes" * 1000)
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()

    def _no_network(url):
        raise AssertionError("network reached despite verified destination")

    monkeypatch.setattr(m, "taille_totale", _no_network)
    # Returns without any network call: the verified file IS the download.
    assert m.telecharger("https://invalid.invalid/x.gguf", str(dest), 2, sha256_attendu=digest) is None
    assert dest.read_bytes() == b"pinned-bytes" * 1000


def test_redownload_quand_dest_diverge_du_pin(tmp_path, monkeypatch):
    m = load_module()
    dest = tmp_path / "model.gguf"
    dest.write_bytes(b"corrupt-or-stale" * 1000)
    good = hashlib.sha256(b"something-else").hexdigest()

    def _sentinel(url):
        raise RuntimeError("reached taille_totale: re-download path taken")

    monkeypatch.setattr(m, "taille_totale", _sentinel)
    with pytest.raises(RuntimeError, match="reached taille_totale"):
        m.telecharger("https://invalid.invalid/x.gguf", str(dest), 2, sha256_attendu=good)


def test_pas_de_skip_sans_pin(tmp_path, monkeypatch):
    m = load_module()
    dest = tmp_path / "model.gguf"
    dest.write_bytes(b"whatever" * 1000)

    def _sentinel(url):
        raise RuntimeError("reached taille_totale: no pin, no skip")

    monkeypatch.setattr(m, "taille_totale", _sentinel)
    monkeypatch.setattr(m, "resolve_hf_sha256", lambda url: None)  # no verifiable digest
    with pytest.raises(RuntimeError, match="reached taille_totale"):
        m.telecharger("https://invalid.invalid/x.gguf", str(dest), 2, sha256_attendu=None)
