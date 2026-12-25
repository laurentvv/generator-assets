"""System load gate shared by the job worker and the dashboard card.

Runs scripts/check_charge_systeme.py: exit 1 refuses the launch, any other
outcome (measurement error, missing script, timeout) allows it — mirrors
workflows/qwen_image.
"""

import asyncio
import logging
import sys
from typing import Callable, Optional, Tuple

from server import paths

logger = logging.getLogger(__name__)

GATE_TIMEOUT_S = 330


async def run_load_gate(
    on_spawn: Optional[Callable[[asyncio.subprocess.Process], None]] = None,
) -> Tuple[bool, str]:
    """Return (allowed, output). `on_spawn` receives the process (cancellation)."""
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, str(paths.SCRIPT_CHECK_CHARGE),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        if on_spawn is not None:
            on_spawn(proc)
        raw, _ = await asyncio.wait_for(proc.communicate(), timeout=GATE_TIMEOUT_S)
    except (OSError, asyncio.TimeoutError) as exc:
        reason = str(exc) or type(exc).__name__
        logger.warning("webui: load gate failed to run (%s) — allowing job", reason)
        return True, f"load gate unavailable: {reason}\n"
    finally:
        if proc is not None:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            # Release the pipe transport inside the live loop — on the Windows
            # proactor a loop ending right after leaves it to the GC on the
            # dead loop ('Event loop is closed' noise). Same guard as the
            # shared jobs.JobManager._release_transport pattern.
            transport = getattr(proc, "_transport", None)
            if transport is not None:
                try:
                    transport.close()
                except Exception:  # noqa: BLE001 — already closed / loop shutting down
                    pass
            await asyncio.sleep(0)
    if proc.returncode == 1:
        logger.warning("webui: load gate refused the launch (exit 1)")
    return proc.returncode != 1, raw.decode("utf-8", errors="replace")
