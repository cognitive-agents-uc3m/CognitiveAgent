"""Puerta para abrir /proyeccion desde otro equipo (tunel de Cloudflare).

Como la de alertas, el tunel apunta a esta aplicacion minima y no al servidor del profesor.
Solo deja pasar lo que usa la ventana de proyeccion:
  ver   /proyeccion, la diapositiva actual (imagen) y el estado de la proyeccion
  usar  pasar diapositiva (+1/-1) y senalar un punto (x, y entre 0 y 1)
Nada mas: ni /profesor, ni /revision, ni chat, aclaraciones, avisos o evidencias.
"""
from __future__ import annotations

import re

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

_SESION = re.compile(r"^[a-f0-9]{32}$")


def create_projection_proxy(target: str = "http://127.0.0.1:7870", *, transport=None) -> FastAPI:
    """`transport` solo se usa en las pruebas (httpx.MockTransport)."""
    destino = target.rstrip("/")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    async def pedir(metodo: str, ruta: str, *, params=None, json=None) -> httpx.Response:
        try:
            async with httpx.AsyncClient(timeout=15.0, trust_env=False, transport=transport) as c:
                return await c.request(metodo, destino + ruta, params=params, json=json)
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=503, detail="La aplicación del profesor no está en marcha.") from exc

    def sesion(session_id: str) -> str:
        if not _SESION.fullmatch(session_id):
            raise HTTPException(status_code=404)
        return session_id

    @app.get("/", include_in_schema=False)
    async def raiz():
        return RedirectResponse("/proyeccion")

    @app.get("/proyeccion", include_in_schema=False)
    async def pagina():
        r = await pedir("GET", "/proyeccion")
        return Response(r.content, status_code=r.status_code, media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-cache"})

    @app.get("/api/classroom/sessions", include_in_schema=False)
    async def clases():
        # Solo el identificador de la clase en curso: el original lleva titulo, aclaraciones...
        r = await pedir("GET", "/api/classroom/sessions")
        datos = r.json() if r.status_code == 200 else {}
        return JSONResponse({"sessions": [{"session_id": s["session_id"]}
                                          for s in datos.get("sessions", [])[:1]]},
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/teacher/sessions/{session_id}/projection", include_in_schema=False)
    async def estado(session_id: str):
        r = await pedir("GET", f"/api/teacher/sessions/{sesion(session_id)}/projection")
        return JSONResponse(r.json(), status_code=r.status_code, headers={"Cache-Control": "no-store"})

    @app.get("/api/teacher/sessions/{session_id}/slide/image", include_in_schema=False)
    async def imagen(session_id: str, request: Request):
        params = {"hd": "1" if request.query_params.get("hd") else "0",
                  "k": request.query_params.get("k", "")[:200]}
        r = await pedir("GET", f"/api/teacher/sessions/{sesion(session_id)}/slide/image", params=params)
        if r.status_code != 200:
            return Response(status_code=r.status_code)
        return Response(r.content, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})

    @app.post("/api/teacher/sessions/{session_id}/slide", include_in_schema=False)
    async def pasar(session_id: str, request: Request):
        try:
            delta = int((await request.json()).get("delta"))
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(status_code=422, detail="Movimiento no válido.") from None
        if delta not in (-1, 1):
            raise HTTPException(status_code=422, detail="Solo se puede avanzar o retroceder una diapositiva.")
        r = await pedir("POST", f"/api/teacher/sessions/{sesion(session_id)}/slide", json={"delta": delta})
        return JSONResponse({"ok": r.status_code == 200}, status_code=200 if r.status_code == 200 else r.status_code)

    @app.post("/api/teacher/sessions/{session_id}/pointer", include_in_schema=False)
    async def senalar(session_id: str, request: Request):
        try:
            cuerpo = await request.json()
            x, y = float(cuerpo.get("x")), float(cuerpo.get("y"))
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(status_code=422, detail="Coordenadas no válidas.") from None
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise HTTPException(status_code=422, detail="Coordenadas fuera de la diapositiva.")
        r = await pedir("POST", f"/api/teacher/sessions/{sesion(session_id)}/pointer",
                        json={"x": x, "y": y, "source": "mouse", "click": cuerpo.get("click") is True})
        return JSONResponse(r.json(), status_code=r.status_code)

    return app
