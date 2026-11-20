from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import httpx
from fastapi.testclient import TestClient

from cognitive_agent.adapters.inbound.gradio.student_app import StudentUiAdapter
from cognitive_agent.adapters.inbound.http.alerts_proxy import create_alerts_proxy
from cognitive_agent.adapters.inbound.http.app import create_app
from cognitive_agent.application.dto import LoadDeckCommand, StartSessionCommand, TranscriptFragmentCommand
from cognitive_agent.domain.value_objects.identifiers import ClarificationId, DeckId, SessionId, SlideIdentifier
from cognitive_agent.domain.value_objects.slide_description import DescriptionFormat, SlideDescription
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container


def _esperar(container, cid):
    for _ in range(200):
        c = container.clarifications.get(ClarificationId(cid))
        if c and c.status.is_terminal:
            return c
        time.sleep(0.05)


class AlertsTests(unittest.TestCase):
    def setUp(self):
        settings = load_settings(
            root=Path(__file__).resolve().parents[1],
            overrides={
                "persistence": {"backend": "memory"},
                "llm": {"provider": "fake", "detection_provider": "fake",
                        "clarification_provider": "fake", "notes_provider": "fake",
                        "deixis_provider": "fake"},
                "stt": {"provider": "fake"},
                "deixis": {"detector": "rules"},
                "telemetry": {"enabled": False, "sink": "null"},
            },
        )
        self.container = build_container(settings)
        self.sid = SessionId(self.container.start_session.execute(StartSessionCommand(title="Tema 3")).session_id)
        self.container.load_deck.execute(LoadDeckCommand(session_id=self.sid, deck_id="deck", slide_count=1))
        self.container.descriptions.save(SlideDescription(
            slide=SlideIdentifier(DeckId("deck"), 0),
            content="Diagrama de clases: Usuario tiene nombre y correo.", fmt=DescriptionFormat.TEXT))

    def tearDown(self):
        self.container.shutdown()

    def test_only_teacher_relevant_alerts_in_order(self):
        r = self.container.process_fragment.execute(
            TranscriptFragmentCommand(session_id=self.sid, text="Aquí tenéis la clase Usuario"))
        _esperar(self.container, r.clarification_id)
        ui = StudentUiAdapter(self.container, self.sid)
        ui.mark_for_review("a")             # silenciosa: no debe salir
        ui.report_clarification("a")        # No entendi
        with TestClient(create_app(container=self.container)) as client:
            def post(url, **_):
                return client.post(url.replace("http://127.0.0.1:7870", ""))
            time.sleep(0.01)
            with mock.patch("httpx.post", side_effect=post):
                ui.request_clarification("a")
            _esperar(self.container, ui._peticiones["a"])
            for _ in range(100):  # el evento "lista" se publica justo despues de guardarla
                d = client.get("/api/alerts").json()
                if len(d["alerts"]) == 3:
                    break
                time.sleep(0.05)
            self.assertEqual(d["session"], {"key": self.sid.value[:8], "title": "Tema 3"})
            self.assertEqual([a["type"] for a in d["alerts"]], ["no_entendi", "peticion", "respuesta"])
            self.assertEqual(d["alerts"][0]["where"], "Diapositiva 1")
            self.assertIn("Aquí tenéis la clase Usuario", d["alerts"][1]["detail"])
            # Vista de un vistazo: lugar corto, pista breve y aclaración para agrupar.
            no_entendi, peticion, respuesta = d["alerts"]
            self.assertEqual(no_entendi["short_where"], "Diap. 1")
            self.assertEqual(no_entendi["hint"], "«Aquí»")
            self.assertEqual(no_entendi["clarification_id"], r.clarification_id)
            self.assertEqual(peticion["hint"], "")  # la petición no tiene expresión del profesor
            self.assertEqual(peticion["clarification_id"], respuesta["clarification_id"])
            # Solo lo nuevo desde la ultima consulta.
            ultima = d["alerts"][-1]["at"]
            self.assertEqual(client.get(f"/api/alerts?since={ultima}").json()["alerts"], [])
            self.assertEqual(client.get("/alertas").status_code, 200)

    def test_repeated_no_entendi_raises_the_banner(self):
        r = self.container.process_fragment.execute(
            TranscriptFragmentCommand(session_id=self.sid, text="Aquí tenéis la clase Usuario"))
        _esperar(self.container, r.clarification_id)
        for alumno in ("a", "b", "c"):
            StudentUiAdapter(self.container, self.sid).report_clarification(alumno)
        with TestClient(create_app(container=self.container)) as client:
            d = client.get("/api/alerts").json()
            self.assertEqual(d["repeated"]["recent"], 3)

    def test_no_class_no_alerts(self):
        self.container.end_session.execute(self.sid)
        with TestClient(create_app(container=self.container)) as client:
            self.assertEqual(client.get("/api/alerts").json(), {"session": None, "alerts": [], "repeated": None})


class AlertsProxyTests(unittest.TestCase):
    def setUp(self):
        self.pedidas = []

        def responder(request: httpx.Request) -> httpx.Response:
            self.pedidas.append(str(request.url))
            if request.url.path == "/alertas":
                return httpx.Response(200, text="<html>alertas</html>")
            return httpx.Response(200, json={"session": None, "alerts": [], "repeated": None})

        self.client = TestClient(create_alerts_proxy(transport=httpx.MockTransport(responder)))

    def test_forwards_only_the_alerts_page_and_feed(self):
        self.assertEqual(self.client.get("/alertas").text, "<html>alertas</html>")
        self.assertEqual(self.client.get("/api/alerts?since=12.5").json()["alerts"], [])
        self.assertEqual(self.pedidas[-1], "http://127.0.0.1:7870/api/alerts?since=12.5")
        self.assertEqual(self.client.get("/", follow_redirects=False).headers["location"], "/alertas")

    def test_everything_else_is_closed(self):
        for ruta in ("/profesor", "/revision", "/proyeccion", "/docs", "/openapi.json",
                     "/api/teacher/sessions", "/api/evidence/sessions", "/static/control.js"):
            self.assertEqual(self.client.get(ruta).status_code, 404, ruta)
        self.assertEqual(self.client.post("/api/alerts").status_code, 405)
        self.assertEqual(len(self.pedidas), 0)

    def test_bad_since_is_sanitised(self):
        self.client.get("/api/alerts?since=../../profesor")
        self.assertEqual(self.pedidas[-1], "http://127.0.0.1:7870/api/alerts?since=0")


if __name__ == "__main__":
    unittest.main()
