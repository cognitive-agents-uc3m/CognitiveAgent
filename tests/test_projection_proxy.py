from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import httpx
from fastapi.testclient import TestClient

from cognitive_agent.adapters.inbound.http.projection_proxy import create_projection_proxy

SID = "0123456789abcdef0123456789abcdef"


class ProjectionProxyTests(unittest.TestCase):
    def setUp(self):
        self.pedidas = []

        def responder(request: httpx.Request) -> httpx.Response:
            cuerpo = json.loads(request.content) if request.content else None
            self.pedidas.append((request.method, request.url.path, dict(request.url.params), cuerpo))
            ruta = request.url.path
            if ruta == "/proyeccion":
                return httpx.Response(200, text="<html>proyeccion</html>")
            if ruta == "/api/classroom/sessions":
                return httpx.Response(200, json={"sessions": [{
                    "session_id": SID, "title": "Tema 3", "latest_clarification": {"text": "privado"}}]})
            if ruta.endswith("/projection"):
                return httpx.Response(200, json={"active": True, "has_slides": True, "index": 0})
            if ruta.endswith("/slide/image"):
                return httpx.Response(200, content=b"\x89PNG", headers={"content-type": "image/png"})
            return httpx.Response(200, json={"ok": True})

        self.client = TestClient(create_projection_proxy(transport=httpx.MockTransport(responder)))
        self.base = f"/api/teacher/sessions/{SID}"

    def test_what_the_projection_window_needs(self):
        self.assertEqual(self.client.get("/proyeccion").text, "<html>proyeccion</html>")
        self.assertEqual(self.client.get(f"{self.base}/projection").json()["index"], 0)
        self.assertEqual(self.client.get(f"{self.base}/slide/image?hd=1&k=x").content, b"\x89PNG")
        self.assertTrue(self.client.post(f"{self.base}/slide", json={"delta": 1}).json()["ok"])
        self.client.post(f"{self.base}/pointer", json={"x": 0.5, "y": 0.25, "source": "gesture"})
        self.assertEqual(self.pedidas[-1][3], {"x": 0.5, "y": 0.25, "source": "mouse", "click": False})
        self.client.post(f"{self.base}/pointer", json={"x": 0.5, "y": 0.25, "click": True})
        self.assertTrue(self.pedidas[-1][3]["click"])

    def test_class_list_only_carries_the_id(self):
        d = self.client.get("/api/classroom/sessions").json()
        self.assertEqual(d, {"sessions": [{"session_id": SID}]})

    def test_everything_else_is_closed(self):
        for ruta in ("/profesor", "/revision", "/alertas", "/docs", "/openapi.json",
                     f"{self.base}", f"{self.base}/feedback", f"{self.base}/feedback/report",
                     "/api/evidence/sessions", "/api/alerts", f"/api/classroom/sessions/{SID}/conversation/export"):
            self.assertEqual(self.client.get(ruta).status_code, 404, ruta)
        for ruta in (f"{self.base}/end", f"{self.base}/transcript", f"{self.base}/deck/upload", "/api/teacher/sessions"):
            self.assertIn(self.client.post(ruta, json={}).status_code, (404, 405), ruta)
        self.assertEqual(self.pedidas, [])

    def test_inputs_are_validated(self):
        self.assertEqual(self.client.post(f"{self.base}/slide", json={"delta": 5}).status_code, 422)
        self.assertEqual(self.client.post(f"{self.base}/pointer", json={"x": 2, "y": 0}).status_code, 422)
        self.assertEqual(self.client.get("/api/teacher/sessions/..%2Fevidence/projection").status_code, 404)
        self.assertEqual(self.client.get("/api/teacher/sessions/zz/projection").status_code, 404)
        self.assertEqual(self.pedidas, [])


if __name__ == "__main__":
    unittest.main()
