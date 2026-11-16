"""Servidor minimo de la ventana de proyeccion para el tunel.

    python proyeccion_local.py --port 7873 --target http://127.0.0.1:7870

Lo arranca local-up.ps1 -Tunel. Ver src/cognitive_agent/adapters/inbound/http/projection_proxy.py.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))


def main() -> int:
    import uvicorn
    from cognitive_agent.adapters.inbound.http.projection_proxy import create_projection_proxy

    parser = argparse.ArgumentParser(description="Ventana de proyeccion para otro equipo.")
    parser.add_argument("--port", type=int, default=7873)
    parser.add_argument("--target", default="http://127.0.0.1:7870")
    args = parser.parse_args()
    uvicorn.run(create_projection_proxy(args.target), host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
