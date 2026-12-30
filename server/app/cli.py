"""CLI entrypoint (`qel-server`) for launching the QEL Control Plane."""

from __future__ import annotations

from pathlib import Path
import uvicorn

from .config import load_config


def main() -> None:
    cfg = load_config()
    server_dir = str(Path(__file__).resolve().parents[1])
    uvicorn.run(
        "app.main:app",
        app_dir=server_dir,
        host=cfg.host,
        port=cfg.port,
    )


if __name__ == "__main__":
    main()
