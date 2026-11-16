"""Puerta de solo lectura para ver /alertas desde otro equipo (tunel de Cloudflare).

El tunel no apunta al servidor del profesor (que tiene /profesor, /revision y toda la API),
sino a esta aplicacion minima, que solo reenvia dos GET: la pagina /alertas y /api/alerts.
Cualquier otra ruta devuelve 404, asi que quien tenga el enlace no puede tocar la clase.
"""
from __future__ import annotations

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response


def create_alerts_proxy(target: str = "http://127.0.0.1:7870", *, transport=None) -> FastAPI:
    """`transport` solo se usa en las pruebas (httpx.MockTransport)."""
    destino = target.rstrip("/")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    async def pedir(ruta: str, params: dict | None = None) -> httpx.Response:
        async with httpx.AsyncClient(timeout=10.0, trust_env=False, transport=transport) as cliente:
            return await cliente.get(destino + ruta, params=params)

    @app.get("/", include_in_schema=False)
    async def raiz():
        return RedirectResponse("/alertas")

    @app.get("/alertas", include_in_schema=False)
    async def pagina():
        try:
            r = await pedir("/alertas")
        except httpx.HTTPError:
            return Response("La aplicación del profesor no está en marcha.", status_code=503,
                            media_type="text/plain; charset=utf-8")
        return Response(r.content, status_code=r.status_code, media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-cache"})

    @app.get("/api/alerts", include_in_schema=False)
    async def alertas(request: Request):
        since = request.query_params.get("since", "0")
        try:
            float(since)
        except ValueError:
            since = "0"
        try:
            r = await pedir("/api/alerts", {"since": since})
        except httpx.HTTPError:
            return JSONResponse({"detail": "La aplicación del profesor no está en marcha."}, status_code=503)
        return JSONResponse(r.json(), status_code=r.status_code, headers={"Cache-Control": "no-store"})

    return app
