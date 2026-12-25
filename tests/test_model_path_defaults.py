#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Model default paths must flow through core.config (AGENTS.md §1: machine
paths are never hardcoded outside the configuration layer). Pins the audio
modules to the MODEL_DIR env-overridable default."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import config  # noqa: E402
from core.audio_restore import MODELE_REUSE_NEMOTRONLABS  # noqa: E402
from core.audio_upscale import (  # noqa: E402
    MODELE_UNIVERSR_AUDIO,
    MODELE_UNIVERSR_SPEECH,
)


def test_audio_model_defaults_follow_config():
    assert MODELE_REUSE_NEMOTRONLABS.startswith(config.DEFAULT_MODEL_DIR)
    assert MODELE_UNIVERSR_AUDIO.startswith(config.DEFAULT_MODEL_DIR)
    assert MODELE_UNIVERSR_SPEECH.startswith(config.DEFAULT_MODEL_DIR)
