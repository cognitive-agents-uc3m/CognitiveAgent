from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

from cognitive_agent.adapters.inbound.gradio.student_app import StudentUiAdapter
from cognitive_agent.adapters.inbound.http.app import create_app
from cognitive_agent.adapters.outbound.persistence.serialization import notes_from_dict, notes_to_dict
from cognitive_agent.application.dto import (
    InsertClarificationCommand,
    LoadDeckCommand,
    StartSessionCommand,
    TranscriptFragmentCommand,
)
from cognitive_agent.domain.value_objects.identifiers import (
    ClarificationId,
    DeckId,
    SessionId,
    SlideIdentifier,
)
from cognitive_agent.domain.value_objects.slide_description import DescriptionFormat, SlideDescription
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container


class ReviewLaterTests(unittest.TestCase):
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
        self.sid = SessionId(self.container.start_session.execute(StartSessionCommand(title="Repaso")).session_id)
        self.container.load_deck.execute(LoadDeckCommand(session_id=self.sid, deck_id="deck", slide_count=2))
        self.container.descriptions.save(SlideDescription(
            slide=SlideIdentifier(DeckId("deck"), 0),
            content="Diagrama de clases: Usuario tiene nombre y correo.", fmt=DescriptionFormat.TEXT))
        r = self.container.process_fragment.execute(
            TranscriptFragmentCommand(session_id=self.sid, text="Aquí tenéis la clase Usuario"))
        for _ in range(200):
            c = self.container.clarifications.get(ClarificationId(r.clarification_id))
            if c and c.status.is_terminal:
                break
            time.sleep(0.05)
        self.cid = r.clarification_id
        self.ui = StudentUiAdapter(self.container, self.sid)

    def tearDown(self):
        self.container.shutdown()

    def test_adds_a_review_line_to_the_notes_once(self):
        mensaje, notas = self.ui.mark_for_review("alumno-1")
        self.assertIn("Marcada para revisar", mensaje)
        self.assertIn("[Revisar — Diapositiva 1]", notas)
        self.assertIn("Lo que dijo el profesor: «Aquí tenéis la clase Usuario»", notas)
        mensaje, notas = self.ui.mark_for_review("alumno-1")
        self.assertIn("Ya la habías marcado", mensaje)
        self.assertIsNone(notas)
        self.assertEqual(self.ui.notes_text().count("[Revisar"), 1)

    def test_does_not_block_inserting_the_clarification(self):
        self.ui.mark_for_review("alumno-1")
        vista = self.container.insert_clarification.execute(
            InsertClarificationCommand(session_id=self.sid, requested_by_student=True))
        self.assertIn("[Aclaración — Diapositiva 1]", vista.text)
        self.assertIn("[Revisar — Diapositiva 1]", vista.text)

    def test_review_line_survives_saving_the_notes(self):
        self.ui.mark_for_review("alumno-1")
        notas = self.container.notes.get(self.sid)
        copia = notes_from_dict(notes_to_dict(notas))
        self.assertTrue(copia.has_review(ClarificationId(self.cid)))
        self.assertFalse(copia.has_clarification(ClarificationId(self.cid)))

    def test_silent_in_class_but_in_the_teacher_summary(self):
        self.ui.mark_for_review("alumno-1")
        self.ui.mark_for_review("alumno-2")
        with TestClient(create_app(container=self.container)) as client:
            base = f"/api/teacher/sessions/{self.sid.value}"
            self.assertEqual(client.get(f"{base}/feedback").json()["total"], 0)  # sin aviso en clase
            informe = client.get(f"{base}/feedback/report").json()
            self.assertEqual(informe["items"], [])
            [item] = informe["review_items"]
            self.assertEqual((item["clarification_id"], item["students"]), (self.cid, 2))
            self.assertEqual(item["trigger_fragment"], "Aquí tenéis la clase Usuario")
        acciones = [r["action"] for r in self.container.evidence.records(self.sid.value) if r["kind"] == "alumno"]
        self.assertEqual(acciones.count("revisar_luego"), 2)

    def test_whiteboard_class_is_labelled_as_pizarra(self):
        otra = SessionId(self.container.start_session.execute(StartSessionCommand(title="Pizarra")).session_id)
        notas = self.container.notes.get_or_create(otra)
        entrada = notas.insert_review(clarification_id=ClarificationId(self.cid),
                                      slide=SlideIdentifier(DeckId(f"pizarra-{otra.value}"), 0),
                                      text="La derivada es 2x.", at=self.container.clock.now(),
                                      whiteboard=True)
        self.assertTrue(entrada.render().startswith("[Revisar — Pizarra] La derivada es 2x."))


if __name__ == "__main__":
    unittest.main()
