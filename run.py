"""Entry point to start the Photo Booth server."""

from __future__ import annotations

import uvicorn

from app.config import load_config


def main() -> None:
    cfg = load_config()
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=cfg.server.host,
        port=cfg.server.port,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
