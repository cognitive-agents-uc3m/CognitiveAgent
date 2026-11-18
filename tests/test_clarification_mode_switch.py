"""Boton de /profesor «Aclarar desde: Diapositiva | Pizarra»."""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

from cognitive_agent.adapters.inbound.gradio.student_app import StudentUiAdapter
from cognitive_agent.adapters.inbound.http.alerts_router import _donde
from cognitive_agent.adapters.inbound.http.app import create_app
from cognitive_agent.adapters.outbound.whiteboard import (
    ClarificationModeStore,
    ModeRoutingClarificationGenerator,
)
from cognitive_agent.application.dto import InsertClarificationCommand, StartSessionCommand
from cognitive_agent.domain.entities.clarification import Clarification, ClarificationStatus
from cognitive_agent.domain.value_objects.identifiers import (
    ClarificationId,
    DeckId,
    SessionId,
    SlideIdentifier,
)
from cognitive_agent.domain.value_objects.prompt import PromptRef
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container

T = datetime(2026, 11, 17, 10, 0, tzinfo=timezone.utc)
PIZARRA = PromptRef("aclaracion_pizarra", "v1")
PDF = PromptRef("clarification", "v3")


def aclaracion(session_id, *, deck="deck", index=1, prompt=PIZARRA,
               status=ClarificationStatus.READY, text="Se refiere a la derivada."):
    return Clarification(
        clarification_id=ClarificationId.new(), session_id=session_id,
        slide=SlideIdentifier(DeckId(deck), index), trigger_fragment="esto de aqui",
        description_used="", text=text, status=status, requested_at=T, completed_at=T,
        prompt_ref=prompt)


class RoutingTests(unittest.TestCase):
    class Fuente:
        def __init__(self, nombre):
            self.nombre = nombre

        def generate(self, context):
            return self.nombre

    def contexto(self, descripcion):
        return SimpleNamespace(session_id=SessionId("a" * 32), slide_description=descripcion)

    def test_diapositiva_keeps_the_automatic_behaviour(self):
        modos = ClarificationModeStore()
        r = ModeRoutingClarificationGenerator(self.Fuente("pdf"), self.Fuente("foto"), mode_of=modos.get)
        self.assertEqual(r.generate(self.contexto("descripcion lista")), "pdf")
        self.assertEqual(r.generate(self.contexto("")), "foto")

    def test_pizarra_always_uses_the_photo(self):
        modos = ClarificationModeStore()
        modos.set("a" * 32, "pizarra")
        r = ModeRoutingClarificationGenerator(self.Fuente("pdf"), self.Fuente("foto"), mode_of=modos.get)
        self.assertEqual(r.generate(self.contexto("descripcion lista")), "foto")

    def test_without_store_nothing_changes(self):
        r = ModeRoutingClarificationGenerator(self.Fuente("pdf"), self.Fuente("foto"))
        self.assertEqual(r.generate(self.contexto("descripcion lista")), "pdf")

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            ClarificationModeStore().set("x", "otro")


class LabelTests(unittest.TestCase):
    sid = SessionId("b" * 32)

    def test_labels(self):
        self.assertEqual(aclaracion(self.sid, prompt=PDF).place_label, "Diapositiva 2")
        self.assertEqual(aclaracion(self.sid).place_label, "Pizarra (diapositiva 2)")
        self.assertEqual(aclaracion(self.sid, deck=f"pizarra-{self.sid.value}", index=0).place_label,
                         "Pizarra")
        # Todas nacen con el prompt de pizarra: una de PDF que falla sigue siendo «Diapositiva».
        fallida = aclaracion(self.sid, status=ClarificationStatus.FAILED, text="")
        self.assertEqual(fallida.place_label, "Diapositiva 2")

    def test_alerts_use_the_same_label(self):
        self.assertEqual(_donde(aclaracion(self.sid)), "Pizarra (diapositiva 2)")
        self.assertEqual(_donde(aclaracion(self.sid, prompt=PDF)), "Diapositiva 2")


class ClassTests(unittest.TestCase):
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
            StartSessionCommand(title="Modo")).session_id)

    def tearDown(self):
        self.container.shutdown()

    def test_endpoint_only_with_pdf_resets_on_new_pdf_and_is_recorded(self):
        base = f"/api/teacher/sessions/{self.sid.value}"
        with TestClient(create_app(container=self.container)) as client:
            sin_pdf = client.get(f"{base}/clarification-mode").json()
            self.assertEqual((sin_pdf["available"], sin_pdf["mode"]), (False, "pizarra"))
            self.assertEqual(client.put(f"{base}/clarification-mode", json={"mode": "pizarra"}).status_code, 409)

            client.post(f"{base}/deck", json={"deck_id": "deck", "slide_count": 3})
            self.assertEqual(client.get(f"{base}/clarification-mode").json()["mode"], "diapositiva")
            self.assertEqual(client.put(f"{base}/clarification-mode", json={"mode": "otro"}).status_code, 422)
            d = client.put(f"{base}/clarification-mode", json={"mode": "pizarra"}).json()
            self.assertEqual((d["available"], d["mode"]), (True, "pizarra"))
            self.assertEqual(self.container.clarification_mode.get(self.sid.value), "pizarra")

            # La diapositiva actual (lo que ve /proyeccion) no cambia con el modo.
            proyeccion = client.get(f"{base}/projection").json()
            self.assertTrue(proyeccion["has_slides"])
            self.assertEqual(proyeccion["count"], 3)

            client.post(f"{base}/deck", json={"deck_id": "deck2", "slide_count": 2})
            self.assertEqual(client.get(f"{base}/clarification-mode").json()["mode"], "diapositiva")

            resumen = client.get(f"/api/evidence/sessions/{self.sid.value}").json()
            acciones = [a["action"] for a in resumen["teacher_actions"]]
            self.assertEqual(acciones, ["modo_pizarra", "modo_diapositiva"])
            self.assertIn("Pizarra", resumen["teacher_actions"][0]["label"])

    def test_student_sees_pizarra_with_its_slide_in_notes_and_lists(self):
        ui = StudentUiAdapter(self.container, self.sid)
        de_pizarra = aclaracion(self.sid)
        self.container.clarifications.save(de_pizarra)
        self.container.clarifications.save(aclaracion(self.sid, prompt=PDF, text="La ultima."))
        [item] = [i for i in ui.previous_clarifications()
                  if i["id"] == de_pizarra.clarification_id.value]
        self.assertEqual(item["donde"], "Pizarra (diapositiva 2)")
        mensaje, notas = ui.insert_previous_clarification("a", de_pizarra.clarification_id.value)
        self.assertEqual(mensaje, "Aclaración de la pizarra insertada en tus apuntes de la diapositiva 2.")
        self.assertIn("[Aclaración — Pizarra (diapositiva 2)] Se refiere a la derivada.", notas)

    def test_f9_and_review_later_label_it_too(self):
        ui = StudentUiAdapter(self.container, self.sid)
        de_pizarra = aclaracion(self.sid)
        self.container.clarifications.save(de_pizarra)
        vista = self.container.insert_clarification.execute(
            InsertClarificationCommand(session_id=self.sid, requested_by_student=True))
        self.assertIn("[Aclaración — Pizarra (diapositiva 2)]", vista.text)
        _, notas = ui.mark_for_review("a")
        self.assertIn("[Revisar — Pizarra (diapositiva 2)]", notas)

    def test_slide_clarifications_keep_their_old_labels(self):
        self.container.clarifications.save(aclaracion(self.sid, prompt=PDF))
        vista = self.container.insert_clarification.execute(
            InsertClarificationCommand(session_id=self.sid, requested_by_student=True))
        self.assertIn("[Aclaración — Diapositiva 2]", vista.text)
        self.assertNotIn("Pizarra", vista.text)


if __name__ == "__main__":
    unittest.main()
