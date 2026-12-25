#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Model default paths must flow through core.config (AGENTS.md §1: machine
paths are never hardcoded outside the configuration layer). Pins the audio
modules to the config-layer default (MODEL_DIR env-overridable)."""

import importlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.audio_restore import MODELE_REUSE_NEMOTRONLABS  # noqa: E402
from core.audio_upscale import (  # noqa: E402
    MODELE_UNIVERSR_AUDIO,
    MODELE_UNIVERSR_SPEECH,
)


def test_audio_model_defaults_keep_their_subfolders():
    assert MODELE_REUSE_NEMOTRONLABS.endswith(
        os.path.join("RE-USE-GGUF", "reuse-nemotronlabs-f32.gguf")
    )
    assert MODELE_UNIVERSR_AUDIO.endswith(
        os.path.join("UniverSR-GGUF", "universr-audio-orig.gguf")
    )
    assert MODELE_UNIVERSR_SPEECH.endswith(
        os.path.join("UniverSR-GGUF", "universr-speech-orig.gguf")
    )


def test_audio_defaults_inherit_config_model_dir():
    """Defaults derive from core.config.DEFAULT_MODEL_DIR at module load — a
    revert to a hardcoded base outside the config layer cannot sneak back.

    Manual set/restore in try/finally: the reloaded audio modules must see the
    sentinel, then be re-reloaded against the restored original (monkeypatch's
    finalizer would run too late, after the reloads)."""
    importlib.reload(importlib.import_module("core.config"))  # fresh, unpatched
    from core import audio_restore, audio_upscale, config

    original = config.DEFAULT_MODEL_DIR
    sentinel = "X:/sentinel-models"
    config.DEFAULT_MODEL_DIR = sentinel
    ar = importlib.reload(audio_restore)
    au = importlib.reload(audio_upscale)
    try:
        assert ar.MODELE_REUSE_NEMOTRONLABS.startswith(sentinel)
        assert au.MODELE_UNIVERSR_AUDIO.startswith(sentinel)
        assert au.MODELE_UNIVERSR_SPEECH.startswith(sentinel)
    finally:
        config.DEFAULT_MODEL_DIR = original
        importlib.reload(audio_restore)
        importlib.reload(audio_upscale)
