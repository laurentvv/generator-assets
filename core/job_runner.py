#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NDJSON job runner for worker subprocesses — progress, abort, bounded errors.

Ported from azakhary/humanoit's services/cloth-bake.mjs one-shot job pattern:
a worker receives a JSON payload on stdin and streams NDJSON on stdout —
`{"progress": "label"}` lines keep the idle timer alive, the FINAL line is the
`{"result": ...}` object returned to the caller. One request owns one job:
closing/cancelling kills the process; there is no persistent queue.

Worker contract (write workers accordingly):
- spawn argv is passed verbatim (python workers: `[sys.executable, "-u", "-B", script]`);
- read the JSON payload from stdin (may be empty), then `print(json.dumps(...), flush=True)`
  lines: any number of `{"progress": "short label"}` then one `{"result": ...}`;
- non-JSON stdout lines are tolerated as log noise (last JSON dict wins);
- a non-zero exit raises JobError carrying the last stderr line, max 220 chars
  (humanoit bounded-error convention — internal messages never cross the boundary).

Timeouts (humanoit bridge.mjs discipline): `idle_timeout` is refreshed by every
progress line (a chatty worker never idles out), `total_timeout` is the
absolute wall cap. `max_stdout_bytes` prevents a runaway worker from being
buffered whole.
"""

import json
import os
import queue
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Optional

QUEUE_ERREUR = 220  # chars of stderr included in a JobError (humanoit bound)
STDERR_TAIL_LINES = 12
POLL_SECONDS = 0.5  # cancellation responsiveness


class JobError(RuntimeError):
    """Failure of an NDJSON worker (non-zero exit, timeout, overflow, cancel).

    The message is deliberately bounded and user-safe — only this crosses the
    boundary (humanoit CommandError pattern, src/automation/errors.js).
    """

    def __init__(self, message: str, returncode: Optional[int] = None, stderr_tail: str = ""):
        super().__init__(message)
        self.returncode = returncode
        self.stderr_tail = stderr_tail


def run_job(
    argv: list[str],
    payload: Any = None,
    *,
    on_progress: Optional[Callable[[str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    idle_timeout: float = 180.0,
    total_timeout: float = 1800.0,
    max_stdout_bytes: int = 64 * 2**20,
    cwd: Optional[str] = None,
    env: Optional[dict] = None,
    etiquette: str = "job",
) -> Any:
    """Runs one NDJSON worker and returns its final result object.

    Raises JobError on: non-zero exit, total/idle timeout, cancel, stdout
    overflow, or a worker that ends without a result line. The process is
    killed in every failure path — no orphan worker survives the call.
    """
    stdin_text = json.dumps(payload) if payload is not None else ""  # fails here, before any spawn
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
        env=env,
    )
    stderr_lines: "queue.Queue[str]" = queue.Queue()
    tail: list[str] = []
    sent: "queue.Queue[str]" = queue.Queue()

    def _drain_stderr() -> None:
        for line in proc.stderr:
            stderr_lines.put(line.rstrip("\n"))

    def _drain_stdout() -> None:
        for line in proc.stdout:
            sent.put(line)

    def _send_payload() -> None:
        try:
            proc.stdin.write(stdin_text)
            proc.stdin.close()
        except (OSError, ValueError):
            pass  # died before even reading its payload — the read loop reports it

    # One thread per pipe: a worker that talks before reading its payload
    # would otherwise deadlock against us once an OS pipe buffer is full.
    readers = [threading.Thread(target=drain, daemon=True) for drain in (_drain_stdout, _drain_stderr)]
    for thread in (*readers, threading.Thread(target=_send_payload, daemon=True)):
        thread.start()

    def _stderr_tail() -> str:
        return " ".join(tail)[-QUEUE_ERREUR:]

    def _kill(reason: str, code: Optional[int] = None) -> JobError:
        try:
            proc.kill()
        except OSError:
            pass
        while True:  # collect whatever stderr arrived before/while dying
            try:
                tail.append(stderr_lines.get_nowait())
            except queue.Empty:
                break
        detail = _stderr_tail()
        return JobError(
            f"[{etiquette}] {reason}" + (f": {detail}" if detail else ""),
            code, detail,
        )

    started = time.monotonic()
    idle_deadline = started + idle_timeout
    total_deadline = started + total_timeout
    result: Any = None
    got_result = False
    sent_bytes = 0
    try:
        while True:
            now = time.monotonic()
            if cancel_event is not None and cancel_event.is_set():
                raise _kill("cancelled by caller")
            if now >= total_deadline:
                raise _kill(f"total timeout after {total_timeout:.0f} s")
            budget = min(idle_deadline - now, total_deadline - now, POLL_SECONDS)
            try:
                line = sent.get(timeout=max(0.05, budget))
            except queue.Empty:
                if proc.poll() is not None:
                    for reader in readers:  # the last lines may still be in the pipe
                        reader.join(timeout=2)
                    if sent.empty():
                        break  # process exited and stdout is fully drained
                    continue
                now = time.monotonic()
                if now >= idle_deadline or now >= total_deadline:
                    raise _kill(f"no worker output for {idle_timeout:.0f} s (idle timeout)")
                continue
            sent_bytes += len(line.encode("utf-8", errors="replace"))
            if sent_bytes > max_stdout_bytes:
                raise _kill(f"stdout exceeded {max_stdout_bytes // 2**20} MiB cap")
            idle_deadline = time.monotonic() + idle_timeout
            text = line.strip()
            if not text:
                continue
            try:
                msg = json.loads(text)
            except json.JSONDecodeError:
                continue  # tolerated log noise
            if isinstance(msg, dict) and "progress" in msg:
                if on_progress:
                    on_progress(str(msg["progress"])[:QUEUE_ERREUR])
            elif isinstance(msg, dict) and "result" in msg:
                result = msg["result"]
                got_result = True
    except BaseException:  # includes a failing on_progress and Ctrl+C
        if proc.poll() is None:
            proc.kill()
        raise

    code = proc.wait(timeout=30)
    while True:
        try:
            tail.append(stderr_lines.get_nowait())
        except queue.Empty:
            break
    if code != 0:
        raise JobError(
            f"[{etiquette}] worker exited with code {code}"
            + (f": {_stderr_tail()}" if tail else ""),
            code, _stderr_tail(),
        )
    if not got_result:
        raise JobError(f"[{etiquette}] worker produced no result line", code)
    return result


def worker_env(extra: Optional[dict] = None) -> dict:
    """Minimal hermetic child env (humanoit managed-python pattern, light form).

    Forces unbuffered stdout so NDJSON lines land immediately; `extra`
    overrides on top. Does NOT scrub the parent environment — engines here
    legitimately need PATH/HF_TOKEN; scrubbing stays at the caller's discretion.
    """
    env = dict(os.environ)
    env.setdefault("PYTHONUNBUFFERED", "1")
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    if extra:
        env.update(extra)
    return env


if __name__ == "__main__":
    # Self-demo: run a trivial inline worker and print its result.
    demo = run_job(
        [sys.executable, "-u", "-B", "-c",
         "import json,sys; sys.stdin.read(); "
         "print(json.dumps({'progress': 'half'}), flush=True); "
         "print(json.dumps({'result': 42}), flush=True)"],
        payload={"x": 1},
        etiquette="demo",
    )
    print(f"demo result: {demo}")
