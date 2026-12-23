"""Entry point: uv run python -m server → http://127.0.0.1:8765 (localhost only)."""

import os

import uvicorn

from server.app import create_app


def main() -> None:
    host = os.environ.get("WEBUI_HOST", "127.0.0.1")
    port = int(os.environ.get("WEBUI_PORT", "8765"))
    # Loopback only: also refuse foreign Host headers (DNS rebinding). When the
    # user exposes the console on purpose, any name may legitimately reach it.
    local = ("127.0.0.1", "localhost")
    uvicorn.run(create_app(allowed_hosts=local if host in local else None), host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
