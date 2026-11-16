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
from cognitive_agent.application.dto import LoadDeckCommand, StartSessionCommand, TranscriptFragmentCommand
from cognitive_agent.domain.value_objects.identifiers import ClarificationId, DeckId, SessionId, SlideIdentifier
from cognitive_agent.domain.value_objects.slide_description import DescriptionFormat, SlideDescription
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container


class RatingTests(unittest.TestCase):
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
        self.sid = SessionId(self.container.start_session.execute(StartSessionCommand(title="Valorar")).session_id)
        self.ui = StudentUiAdapter(self.container, self.sid)

    def tearDown(self):
        self.container.shutdown()

    def _aclaracion(self):
        self.container.load_deck.execute(LoadDeckCommand(session_id=self.sid, deck_id="deck", slide_count=1))
        self.container.descriptions.save(SlideDescription(
            slide=SlideIdentifier(DeckId("deck"), 0),
            content="Diagrama de clases: Usuario tiene nombre y correo.", fmt=DescriptionFormat.TEXT))
        r = self.container.process_fragment.execute(
            TranscriptFragmentCommand(session_id=self.sid, text="Aquí tenéis la clase Usuario"))
        for _ in range(200):
            c = self.container.clarifications.get(ClarificationId(r.clarification_id))
            if c and c.status.is_terminal:
                return r.clarification_id
            time.sleep(0.05)

    def test_without_clarification_nothing_is_recorded(self):
        self.assertIn("No hay ninguna", self.ui.rate_clarification("a", "correcta"))
        self.assertEqual(self.container.evidence.records(self.sid.value)[-1]["kind"], "evento")

    def test_last_rating_of_each_student_counts(self):
        cid = self._aclaracion()
        self.assertIn("guardada: correcta", self.ui.rate_clarification("a", "correcta"))
        self.assertIn("Ya la habías valorado como correcta", self.ui.rate_clarification("a", "correcta"))
        self.assertIn("cambiada: ahora errónea", self.ui.rate_clarification("a", "erronea"))
        self.ui.rate_clarification("b", "correcta")
        self.ui.rate_clarification("c", "insuficiente")
        self.ui.rate_clarification("d", "correcta")
        with TestClient(create_app(container=self.container)) as client:
            d = client.get(f"/api/evidence/sessions/{self.sid.value}").json()
            fila = [f for f in d["clarifications"] if f["clarification_id"] == cid][0]
            self.assertEqual((fila["rating_correct"], fila["rating_insufficient"], fila["rating_wrong"]),
                             (2, 1, 1))
            c = d["counts"]
            self.assertEqual((c["valoraciones_correctas"], c["valoraciones_insuficientes"],
                              c["valoraciones_erroneas"], c["aclaraciones_valoradas"]), (2, 1, 1, 1))
            # Solo evidencias: nada en las alertas del profesor.
            self.assertEqual(client.get("/api/alerts").json()["alerts"], [])


if __name__ == "__main__":
    unittest.main()
