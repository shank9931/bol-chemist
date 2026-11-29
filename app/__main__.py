"""Run the Counter UI: `python -m app` (then open http://localhost:8000)."""

import argparse
import os
from pathlib import Path


def _load_env_file(path: Path) -> None:
    """Tiny .env loader so no python-dotenv dependency is needed."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main() -> None:
    _load_env_file(Path(".env"))
    ap = argparse.ArgumentParser(description="Bol Chemist Counter UI")
    ap.add_argument("--host", default=None)
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args()
    from .server import serve
    serve(args.host, args.port)


if __name__ == "__main__":
    main()
