"""Preguntas escritas por el alumno («detállame el autómata de la izquierda»)."""
from __future__ import annotations

import io
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient
from PIL import Image

from cognitive_agent.adapters.inbound.gradio.student_app import StudentUiAdapter, _lugar_para_alumno
from cognitive_agent.adapters.inbound.http.app import create_app
from cognitive_agent.application.dto import (
    InsertClarificationCommand,
    LoadDeckCommand,
    StartSessionCommand,
    TranscriptFragmentCommand,
)
from cognitive_agent.domain.value_objects.identifiers import ClarificationId, SessionId
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container


class FakeVision:
    def __init__(self):
        self.llamadas = []

    def describe_images(self, *, system, prompt, images, mime_type="image/jpeg"):
        self.llamadas.append({"system": system, "prompt": prompt, "images": images, "mime": mime_type})
        n = len(self.llamadas)
        return SimpleNamespace(text=f"Respuesta {n}: el autómata tiene tres estados.", model="fake-vision",
                               input_tokens=10, output_tokens=5)


class FakeSnapshots:
    def __init__(self):
        buffer = io.BytesIO()
        Image.new("RGB", (64, 48), "white").save(buffer, format="JPEG")
        self.frame = buffer.getvalue()
        self.guardados = []

    def capture(self, session_id):
        return SimpleNamespace(frame=self.frame, board={}, request_id="x", session_id=session_id)

    def save(self, item, record, images=None):
        self.guardados.append(dict(record))

    def records(self, session_id=None):
        return []


class StudentQuestionTests(unittest.TestCase):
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
        self.sid = SessionId(self.container.start_session.execute(
            StartSessionCommand(title="Autómatas")).session_id)
        self.container.load_deck.execute(LoadDeckCommand(session_id=self.sid, deck_id="deck", slide_count=3))
        self.vision = FakeVision()
        self.snapshots = FakeSnapshots()
        preguntas = self.container.student_questions
        preguntas.vision = self.vision
        preguntas.snapshots = self.snapshots
        preguntas.slide_image = lambda context: b"PNG-DIAPOSITIVA"
        self.ui = StudentUiAdapter(self.container, self.sid)

    def tearDown(self):
        self.container.shutdown()

    def preguntar(self, texto):
        r = self.container.process_fragment.ask_by_student(self.sid, texto, min_interval_seconds=0)
        self.assertTrue(r.accepted, r.reason)
        for _ in range(200):
            c = self.container.clarifications.get(ClarificationId(r.clarification_id))
            if c and c.status.is_terminal:
                return c
            time.sleep(0.05)
        self.fail("La pregunta no termino")

    def test_answers_with_the_slide_image_and_the_question(self):
        self.container.process_fragment.execute(
            TranscriptFragmentCommand(session_id=self.sid, text="Hay un autómata a la izquierda"))
        c = self.preguntar("detállame el autómata de la izquierda")
        self.assertEqual(c.status.value, "ready")
        self.assertTrue(c.text.startswith("Respuesta"))
        self.assertTrue(c.is_student_question)
        llamada = self.vision.llamadas[-1]
        self.assertEqual((llamada["images"], llamada["mime"]), ((b"PNG-DIAPOSITIVA",), "image/png"))
        self.assertIn("detállame el autómata de la izquierda", llamada["prompt"])
        self.assertIn("Hay un autómata a la izquierda", llamada["prompt"])
        self.assertIn("nunca más de 30 palabras", llamada["system"])

    def test_follow_up_questions_carry_the_previous_ones(self):
        self.preguntar("detállame el autómata de la izquierda")
        self.preguntar("¿y el estado q2 adónde va?")
        prompt = self.vision.llamadas[-1]["prompt"]
        self.assertIn("Alumno: detállame el autómata de la izquierda", prompt)
        self.assertIn("Respuesta: Respuesta 1", prompt)
        self.assertIn("¿y el estado q2 adónde va?", prompt)

    def test_pizarra_mode_uses_the_camera_photo(self):
        self.container.clarification_mode.set(self.sid.value, "pizarra")
        c = self.preguntar("¿qué pone en la fórmula de arriba?")
        self.assertEqual(c.status.value, "ready")
        self.assertEqual(self.vision.llamadas[-1]["mime"], "image/jpeg")
        self.assertEqual(self.snapshots.guardados[-1]["status"], "ready")
        self.assertEqual(self.snapshots.guardados[-1]["utterance"], "¿qué pone en la fórmula de arriba?")

    def test_validation_and_rate_limit(self):
        pf = self.container.process_fragment
        self.assertEqual(pf.ask_by_student(self.sid, "   ").reason, "pregunta vacia")
        self.assertTrue(pf.ask_by_student(self.sid, "uno").accepted)
        self.assertEqual(pf.ask_by_student(self.sid, "dos").reason, "pregunta repetida")
        larga = pf.ask_by_student(self.sid, "x" * 900, min_interval_seconds=0)
        c = self.container.clarifications.get(ClarificationId(larga.clarification_id))
        self.assertEqual(len(c.student_question), 300)

    def test_teacher_sees_nothing(self):
        c = self.preguntar("detállame el autómata")
        cid = c.clarification_id.value
        # Ni en el historial de eventos que lee /profesor ni en su conversación guardada.
        historial = self.container.events.history(self.sid)
        self.assertFalse([e for e in historial if getattr(getattr(e, "clarification_id", None), "value", None) == cid])
        conversacion = self.container.events.conversation(self.sid)
        self.assertNotIn(c.text, str(conversacion))
        # Ni en /alertas, aunque marque «No entendí».
        self.ui.report_clarification("a")
        with TestClient(create_app(container=self.container)) as client:
            self.assertEqual(client.get("/api/alerts").json()["alerts"], [])
            informe = client.get(f"/api/teacher/sessions/{self.sid.value}/feedback/report").json()
            self.assertEqual((informe["items"], informe["review_items"]), ([], []))
            # Pero sí en /revision, para las evidencias.
            resumen = client.get(f"/api/evidence/sessions/{self.sid.value}").json()
            [fila] = [f for f in resumen["clarifications"] if f["clarification_id"] == cid]
            self.assertEqual((fila["origin"], fila["student_question"]), ("pregunta", "detállame el autómata"))
            self.assertIn("detállame el autómata", fila["prompt"])
            self.assertEqual(resumen["counts"]["preguntas_alumno"], 1)

    def test_notes_and_review_keep_the_question(self):
        c = self.preguntar("detállame el autómata")
        vista = self.container.insert_clarification.execute(
            InsertClarificationCommand(session_id=self.sid, requested_by_student=True))
        self.assertIn("Tu pregunta: «detállame el autómata». Respuesta", vista.text)
        _, notas = self.ui.mark_for_review("a")
        self.assertIn("Tu pregunta: «detállame el autómata»", notas)
        self.assertEqual(self.ui.mark_for_review("a")[0], "Ya la habías marcado para revisar.")
        self.assertEqual(_lugar_para_alumno(c), "Respuesta a «detállame el autómata»")

    def test_endpoint(self):
        with TestClient(create_app(container=self.container)) as client:
            ruta = f"/api/student/sessions/{self.sid.value}/clarification/question"
            r = client.post(ruta, json={"question": "detállame el autómata"}).json()
            self.assertTrue(r["accepted"])
            self.assertEqual(client.post(ruta, json={"question": ""}).status_code, 422)

    def test_shortcut_is_configured(self):
        self.assertEqual(self.container.settings.accessibility.shortcuts["ask_question"], "Alt+Shift+Q")
        self.assertIn("Escribe tu pregunta", self.ui.ask_question("a", "   ")[0])


if __name__ == "__main__":
    unittest.main()
