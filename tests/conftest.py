#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pytest configuration: makes the project directory importable (main, core, workflows).

Test tiers (two-tier split ported from azakhary/humanoit's `test` vs `test:public`):
- default suite: no model, no GPU, no network — runs anywhere in seconds;
- asset-backed tests: mark them `needs_model` / `needs_gpu` and gate the asset
  behind an env var whose NAME appears in the skip reason, so a skip teaches
  the reader what to set (humanoit pattern: `Set HUMANOIT_TEST_BODY_DNA to ...`);
- offline proof: request the `no_network` fixture in any test that must never
  dial out (fail-loud stub, like humanoit's `t.mock.method(globalThis,'fetch',...)`).

Fast suite:  uv run pytest -m "not needs_model and not needs_gpu and not needs_network"
"""

import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def no_network(monkeypatch):
    """Fail loud if the code under test opens any connection."""

    def _deny(*_args, **_kwargs):
        pytest.fail("unexpected network request")

    monkeypatch.setattr(socket.socket, "connect", _deny)
    monkeypatch.setattr(socket.socket, "connect_ex", _deny)
    monkeypatch.setattr(socket, "create_connection", _deny)
    yield
