"""Aclaraciones anteriores del alumno: lista plegada e insercion en la diapositiva que toca."""
from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.inbound.gradio.student_app import STUDENT_JS, StudentUiAdapter
from cognitive_agent.application.dto import StartSessionCommand
from cognitive_agent.domain.entities.clarification import Clarification, ClarificationStatus
from cognitive_agent.domain.entities.student_notes import StudentNotes
from cognitive_agent.domain.services.notes_projection import NotesProjection
from cognitive_agent.domain.value_objects.identifiers import (
    ClarificationId,
    DeckId,
    SessionId,
    SlideIdentifier,
)
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container

T0 = datetime(2026, 11, 16, 10, 0, tzinfo=timezone.utc)
DECK = DeckId("deck")


def diapo(n: int, deck: DeckId = DECK) -> SlideIdentifier:
    return SlideIdentifier(deck, n - 1)


def minuto(m: int) -> datetime:
    return T0 + timedelta(minutes=m)


class PlacementTests(unittest.TestCase):
    """Donde cae una aclaracion anterior dentro de los apuntes."""

    def setUp(self):
        self.notas = StudentNotes.empty(SessionId("s" * 32))

    def _seccion(self, n: int, m: int, texto: str = ""):
        self.notas.insert_slide_tag(diapo(n), at=minuto(m))
        if texto:
            self.notas.append_student_text(texto, at=minuto(m))

    def _insertar(self, n: int, generada: int, texto: str = "ACLARACION"):
        return self.notas.insert_clarification_in_section(
            clarification_id=ClarificationId.new(), slide=diapo(n), text=texto,
            at=minuto(99), generated_at=minuto(generada))

    def test_goes_to_the_end_of_its_slide_not_to_the_end_of_the_notes(self):
        self._seccion(1, 0, "apuntes uno")
        self._seccion(2, 5, "apuntes dos")
        self._seccion(3, 10, "apuntes tres")
        self._insertar(2, generada=6)
        texto = self.notas.render_raw()
        self.assertLess(texto.index("apuntes dos"), texto.index("ACLARACION"))
        self.assertLess(texto.index("ACLARACION"), texto.index("[Diapositiva 3]"))

    def test_slide_visited_twice_uses_the_section_open_when_it_was_generated(self):
        self._seccion(2, 0, "primera vez")
        self._seccion(3, 5, "en medio")
        self._seccion(2, 10, "segunda vez")
        self._insertar(2, generada=3, texto="DE LA PRIMERA")
        self._insertar(2, generada=12, texto="DE LA SEGUNDA")
        texto = self.notas.render_raw()
        self.assertLess(texto.index("primera vez"), texto.index("DE LA PRIMERA"))
        self.assertLess(texto.index("DE LA PRIMERA"), texto.index("[Diapositiva 3]"))
        self.assertLess(texto.index("segunda vez"), texto.index("DE LA SEGUNDA"))

    def test_slide_without_section_gets_its_marker_in_order(self):
        self._seccion(1, 0, "uno")
        self._seccion(3, 5, "tres")
        self._insertar(2, generada=2)
        texto = self.notas.render_raw()
        self.assertLess(texto.index("uno"), texto.index("[Diapositiva 2]"))
        self.assertLess(texto.index("[Diapositiva 2]"), texto.index("ACLARACION"))
        self.assertLess(texto.index("ACLARACION"), texto.index("[Diapositiva 3]"))

    def test_slide_after_every_section_goes_at_the_end(self):
        self._seccion(1, 0, "uno")
        self._insertar(4, generada=2)
        self.assertTrue(self.notas.render_raw().endswith("ACLARACION."))
        self.assertIn("[Diapositiva 4]", self.notas.render_raw())

    def test_only_once(self):
        self._seccion(1, 0, "uno")
        cid = ClarificationId.new()
        kwargs = dict(clarification_id=cid, slide=diapo(1), text="X", at=minuto(9))
        self.assertIsNotNone(self.notas.insert_clarification_in_section(**kwargs))
        self.assertIsNone(self.notas.insert_clarification_in_section(**kwargs))

    def test_student_text_survives_the_next_keystroke(self):
        """Tras insertar en medio, el texto que manda el navegador se reconcilia sin perder
        nada ni restaurar marcas."""
        self._seccion(1, 0, "uno")
        self._seccion(2, 5, "dos")
        self._insertar(1, generada=1)
        texto = self.notas.render_raw() + " y sigo escribiendo"
        resultado = NotesProjection.reconcile(self.notas, texto, at=minuto(100))
        self.assertFalse(resultado.repaired)
        self.assertEqual(self.notas.render_raw(), texto)


class StudentPageTests(unittest.TestCase):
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
            StartSessionCommand(title="Historial")).session_id)
        self.ui = StudentUiAdapter(self.container, self.sid)
        notas = self.container.notes.get_or_create(self.sid)
        with self.container.notes.transaction(self.sid) as notas:
            notas.insert_slide_tag(diapo(1), at=minuto(0))
            notas.append_student_text("apuntes uno", at=minuto(0))
            notas.insert_slide_tag(diapo(2), at=minuto(5))
            notas.append_student_text("apuntes dos", at=minuto(5))
            notas.insert_slide_tag(diapo(3), at=minuto(10))
        self.a = self._aclaracion(1, 1, "Se refiere al titulo.")
        self.b = self._aclaracion(2, 6, "Se refiere a la flecha.")
        self.c = self._aclaracion(3, 11, "Se refiere a la tabla.")  # la ultima: se ve arriba

    def tearDown(self):
        self.container.shutdown()

    def _aclaracion(self, n: int, m: int, texto: str) -> str:
        cid = ClarificationId.new()
        self.container.clarifications.save(Clarification(
            clarification_id=cid, session_id=self.sid, slide=diapo(n),
            trigger_fragment="esto de aqui", description_used="", text=texto,
            status=ClarificationStatus.READY, requested_at=minuto(m), completed_at=minuto(m)))
        return cid.value

    def test_lists_previous_ones_newest_first_without_the_current_one(self):
        items = self.ui.previous_clarifications()
        self.assertEqual([i["id"] for i in items], [self.b, self.a])
        self.assertEqual(items[0]["donde"], "Diapositiva 2")
        self.assertFalse(items[0]["en_apuntes"])

    def test_inserts_into_its_slide_and_only_once(self):
        mensaje, notas = self.ui.insert_previous_clarification("alumno-1", self.a)
        self.assertEqual(mensaje, "Aclaración insertada en tus apuntes de la diapositiva 1.")
        self.assertLess(notas.index("apuntes uno"), notas.index("Se refiere al titulo."))
        self.assertLess(notas.index("Se refiere al titulo."), notas.index("[Diapositiva 2]"))
        self.assertTrue(self.ui.previous_clarifications()[1]["en_apuntes"])
        mensaje, notas = self.ui.insert_previous_clarification("alumno-1", self.a)
        self.assertEqual(mensaje, "Esa aclaración ya está en tus apuntes.")
        self.assertIsNone(notas)
        acciones = [r["action"] for r in self.container.evidence.records(self.sid.value)
                    if r["kind"] == "alumno"]
        self.assertEqual(acciones.count("insertar_aclaracion_anterior"), 1)

    def test_rejects_unknown_or_foreign_ids(self):
        for malo in ("", "no-existe", "x" * 500):
            self.assertEqual(self.ui.insert_previous_clarification("a", malo)[0],
                             "Esa aclaración ya no está disponible.")
        otra = SessionId(self.container.start_session.execute(
            StartSessionCommand(title="Otra")).session_id)
        ajena = ClarificationId.new()
        self.container.clarifications.save(Clarification(
            clarification_id=ajena, session_id=otra, slide=diapo(1), trigger_fragment="",
            description_used="", text="De otra clase", status=ClarificationStatus.READY,
            requested_at=minuto(1)))
        self.assertEqual(self.ui.insert_previous_clarification("a", ajena.value)[0],
                         "Esa aclaración ya no está disponible.")

    def test_whiteboard_ones_go_to_the_end(self):
        cid = ClarificationId.new()
        self.container.clarifications.save(Clarification(
            clarification_id=cid, session_id=self.sid,
            slide=SlideIdentifier(DeckId(f"pizarra-{self.sid.value}"), 0),
            trigger_fragment="", description_used="", text="La derivada es 2x.",
            status=ClarificationStatus.READY, requested_at=minuto(2)))
        self._aclaracion(3, 30, "Otra posterior")  # para que la de pizarra no sea la ultima
        [item] = [i for i in self.ui.previous_clarifications() if i["id"] == cid.value]
        self.assertEqual(item["donde"], "Pizarra")
        mensaje, notas = self.ui.insert_previous_clarification("a", cid.value)
        self.assertIn("pizarra", mensaje)
        self.assertTrue(notas.rstrip().endswith("La derivada es 2x."))

    def test_payload_is_only_resent_when_it_changes(self):
        primero = self.ui.history_payload("a")
        self.assertEqual(len(json.loads(primero)["items"]), 2)
        self.assertIsNone(self.ui.history_payload("a"))
        self.assertIsNotNone(self.ui.history_payload("b"))       # cada alumno, la suya
        self.assertIsNotNone(self.ui.history_payload("a", force=True))
        self._aclaracion(1, 20, "Nueva")
        self.assertEqual(len(json.loads(self.ui.history_payload("a"))["items"]), 3)

    def test_page_has_the_shortcut_and_the_list_code(self):
        self.assertIn("toggle_history: 'historial-toggle'", STUDENT_JS)
        self.assertIn("toggle_history: 'Alt+Shift+H'", STUDENT_JS)
        self.assertEqual(self.container.settings.accessibility.shortcuts["toggle_history"],
                         "Alt+Shift+H")


if __name__ == "__main__":
    unittest.main()
