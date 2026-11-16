"""Servidor minimo de alertas para el tunel (solo /alertas y /api/alerts).

    python alertas_local.py --port 7872 --target http://127.0.0.1:7870

Lo arranca local-up.ps1 -Tunel. Ver src/cognitive_agent/adapters/inbound/http/alerts_proxy.py.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))


def main() -> int:
    import uvicorn
    from cognitive_agent.adapters.inbound.http.alerts_proxy import create_alerts_proxy

    parser = argparse.ArgumentParser(description="Alertas del profesor, solo lectura.")
    parser.add_argument("--port", type=int, default=7872)
    parser.add_argument("--target", default="http://127.0.0.1:7870")
    args = parser.parse_args()
    uvicorn.run(create_alerts_proxy(args.target), host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
