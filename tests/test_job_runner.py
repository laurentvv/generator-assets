#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests of core/job_runner.py: NDJSON worker execution (progress, timeouts, bounds).

Real `python -u -B` subprocesses with inline worker code (no mock, no engine),
in the spirit of tests/test_process.py.
"""

import sys
import threading

import pytest

from core.job_runner import JobError, run_job

WORKER_TEMPLATE = """
import json, sys, time
payload = json.loads(sys.stdin.read() or '{{}}')
{body}
"""


def worker(body):
    return [sys.executable, "-u", "-B", "-c", WORKER_TEMPLATE.format(body=body)]


def test_resultat_finale_et_progression():
    seen = []
    result = run_job(
        worker("print(json.dumps({'progress': 'half'}), flush=True);"
               "print(json.dumps({'result': payload['x'] + 1}), flush=True)"),
        payload={"x": 41},
        on_progress=seen.append,
        etiquette="test",
    )
    assert result == 42
    assert seen == ["half"]


def test_sortie_non_json_toleree_dernier_resultat_gagne():
    result = run_job(worker("print('plain log noise', flush=True);"
                            "print(json.dumps({'result': 1}), flush=True);"
                            "print(json.dumps({'result': 2}), flush=True)"),
                     etiquette="test")
    assert result == 2


def test_code_nonzero_leve_joberror_avec_stderr_tail():
    with pytest.raises(JobError) as excinfo:
        run_job(worker("print('boom detail', file=sys.stderr, flush=True); raise SystemExit(3)"),
                etiquette="test")
    assert excinfo.value.returncode == 3
    assert "boom detail" in excinfo.value.stderr_tail


def test_idle_timeout_tue_le_worker():
    with pytest.raises(JobError, match="idle timeout"):
        run_job(worker("print(json.dumps({'progress': 'start'}), flush=True); time.sleep(60)"),
                idle_timeout=1.0, total_timeout=60, etiquette="test")


def test_total_timeout_tue_le_worker_meme_chatty():
    body = ("for i in range(300):"
            " print(json.dumps({'progress': str(i)}), flush=True); time.sleep(0.05)")
    with pytest.raises(JobError, match="total timeout"):
        run_job(worker(body), idle_timeout=10, total_timeout=2, etiquette="test")


def test_byte_cap_tue_le_worker():
    body = "print('Z' * (4 * 1024 * 1024), flush=True); print('Y' * (4 * 1024 * 1024), flush=True)"
    with pytest.raises(JobError, match="cap"):
        run_job(worker(body), max_stdout_bytes=4 * 1024 * 1024, etiquette="test")


def test_cancel_event_stop_le_worker():
    stop = threading.Event()
    timer = threading.Timer(1.0, stop.set)  # cancel while the worker sleeps
    timer.start()
    try:
        body = ("print(json.dumps({'progress': 'up'}), flush=True); time.sleep(30);"
                " print(json.dumps({'result': 1}), flush=True)")
        with pytest.raises(JobError, match="cancelled"):
            run_job(worker(body), cancel_event=stop, idle_timeout=20, etiquette="test")
    finally:
        timer.cancel()


def test_sans_ligne_resultat_erreur():
    with pytest.raises(JobError, match="no result line"):
        run_job(worker("print(json.dumps({'progress': 'done'}), flush=True)"),
                etiquette="test")


def test_worker_qui_meurt_avant_lire_stdin():
    with pytest.raises(JobError):
        run_job([sys.executable, "-u", "-B", "-c", "raise SystemExit(9)"],
                payload={"x": 1}, etiquette="test")
