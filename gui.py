from __future__ import annotations
import os
import sys
from pathlib import Path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.logging.setup import configure_logging
def _load_local_env() -> None:
    path = Path(__file__).resolve().with_name(".env")
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)
def main() -> int:
    import uvicorn
    _load_local_env()
    settings = load_settings()
    configure_logging(level=settings.logging.level, fmt=settings.logging.format)
    uvicorn.run(
        "cognitive_agent.adapters.inbound.http.app:get_asgi_app",
        factory=True,
        host=settings.server.host,
        port=settings.server.port,
        log_config=None,
    )
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
