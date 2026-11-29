"""Local-first desktop launcher for Aevora Studio Web Control Centre."""

from __future__ import annotations

import argparse
import socket
import threading
import time
import webbrowser
from pathlib import Path
from typing import Optional

from aevora_studio.core.paths import DEFAULT_DB_PATH, DEFAULT_PROJECTS_DIR
from aevora_studio.db.database import init_db


def find_available_port(host: str = "127.0.0.1", preferred_port: int = 8765) -> int:
    """Return preferred_port if free, otherwise bind an ephemeral localhost port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, preferred_port))
            return preferred_port
        except OSError:
            sock.bind((host, 0))
            return int(sock.getsockname()[1])


def launch_studio(
    host: str = "127.0.0.1",
    port: int = 8765,
    db_path: Optional[Path] = None,
    projects_root: Optional[Path] = None,
    open_browser: bool = True,
) -> None:
    """Initialize SQLite database, start FastAPI via Uvicorn, and open browser."""
    import uvicorn
    from aevora_studio.web.app import create_app

    resolved_db = Path(db_path or DEFAULT_DB_PATH)
    resolved_projects = Path(projects_root or DEFAULT_PROJECTS_DIR)
    conn = init_db(resolved_db)
    conn.close()

    actual_port = find_available_port(host, port)
    url = f"http://{host}:{actual_port}"
    app = create_app(db_path=resolved_db, projects_root=resolved_projects)

    if open_browser:
        def _open() -> None:
            time.sleep(1.0)
            webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()

    print(f"Aevora Studio Control Centre running at {url}")
    uvicorn.run(app, host=host, port=actual_port, log_level="info")


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch Aevora Studio Desktop Control Centre")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    launch_studio(host=args.host, port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
