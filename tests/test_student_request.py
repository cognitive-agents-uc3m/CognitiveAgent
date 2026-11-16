from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.inbound.gradio.student_app import StudentUiAdapter
from cognitive_agent.application.dto import (
    LoadDeckCommand,
    StartSessionCommand,
    TranscriptFragmentCommand,
)
from cognitive_agent.application.use_cases.transcript import STUDENT_REQUEST_EXPRESSION
from cognitive_agent.domain.value_objects.identifiers import (
    ClarificationId,
    DeckId,
    SessionId,
    SlideIdentifier,
)
from cognitive_agent.domain.value_objects.slide_description import (
    DescriptionFormat,
    SlideDescription,
)
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container


def _container():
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
    return build_container(settings)


def _esperar(container, cid: str):
    for _ in range(200):
        c = container.clarifications.get(ClarificationId(cid))
        if c and c.status.is_terminal:
            return c
        time.sleep(0.05)
    raise AssertionError("La aclaracion no termino")


class StudentRequestTests(unittest.TestCase):
    def setUp(self):
        self.container = _container()
        self.sid = SessionId(self.container.start_session.execute(
            StartSessionCommand(title="Peticiones")).session_id)

    def tearDown(self):
        self.container.shutdown()

    def _con_pdf(self):
        self.container.load_deck.execute(
            LoadDeckCommand(session_id=self.sid, deck_id="deck", slide_count=1))
        self.container.descriptions.save(SlideDescription(
            slide=SlideIdentifier(DeckId("deck"), 0),
            content="Diagrama de clases: Usuario tiene nombre y correo.",
            fmt=DescriptionFormat.TEXT))

    def test_pdf_mode_uses_last_phrase_and_slide(self):
        self._con_pdf()
        for frase in ("Hoy vemos el modelo de datos", "El usuario tiene dos atributos"):
            self.container.process_fragment.execute(
                TranscriptFragmentCommand(session_id=self.sid, text=frase))
        r = self.container.process_fragment.request_by_student(self.sid)
        self.assertTrue(r.accepted)
        c = _esperar(self.container, r.clarification_id)
        self.assertEqual(c.status.value, "ready")
        self.assertEqual(c.trigger_fragment, "El usuario tiene dos atributos")
        self.assertIn("Hoy vemos el modelo de datos", c.recent_context)
        prompt = [x for x in self.container.evidence.records(self.sid.value)
                  if x["kind"] == "prompt" and x["clarification_id"] == r.clarification_id][0]["prompt"]
        self.assertIn(STUDENT_REQUEST_EXPRESSION, prompt)
        self.assertIn("Usuario tiene nombre y correo", prompt)

    def test_repeated_press_is_ignored(self):
        self._con_pdf()
        self.assertTrue(self.container.process_fragment.request_by_student(self.sid).accepted)
        segunda = self.container.process_fragment.request_by_student(self.sid)
        self.assertFalse(segunda.accepted)
        self.assertEqual(segunda.reason, "peticion repetida")

    def test_whiteboard_mode_asks_for_the_photo(self):
        self.container.snapshots.timeout = 0.2  # nadie envia la foto en el test
        r = self.container.process_fragment.request_by_student(self.sid)
        self.assertTrue(r.accepted)
        c = _esperar(self.container, r.clarification_id)
        self.assertEqual(c.status.value, "failed")
        self.assertIn("foto", c.error)

    def test_student_button_end_to_end(self):
        from fastapi.testclient import TestClient
        from cognitive_agent.adapters.inbound.http.app import create_app
        self._con_pdf()
        ui = StudentUiAdapter(self.container, self.sid)
        with TestClient(create_app(container=self.container)) as client:
            def post(url, **_):
                return client.post(url.replace("http://127.0.0.1:7870", ""))
            with mock.patch("httpx.post", side_effect=post):
                self.assertIn("pedida", ui.request_clarification("nav-1"))
            cid = ui._peticiones["nav-1"]
            _esperar(self.container, cid)
            self.assertEqual(ui.request_status("nav-1"), "")
            self.assertIsNone(ui.request_status("nav-1"))
            d = client.get(f"/api/evidence/sessions/{self.sid.value}").json()
            self.assertEqual(d["clarifications"][0]["origin"], "alumno")
            self.assertEqual(d["counts"]["peticiones_alumno"], 1)
            self.assertIsNotNone(d["clarifications"][0]["total_ms"])

    def test_teacher_unreachable(self):
        import httpx
        ui = StudentUiAdapter(self.container, self.sid)
        with mock.patch("httpx.post", side_effect=httpx.ConnectError("caido")):
            self.assertIn("No se pudo contactar", ui.request_clarification("nav-1"))


if __name__ == "__main__":
    unittest.main()
