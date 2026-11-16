from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

from cognitive_agent.adapters.inbound.http.app import create_app
from cognitive_agent.application.dto import LoadDeckCommand, StartSessionCommand
from cognitive_agent.domain.value_objects.identifiers import SessionId
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container


class ProjectionTests(unittest.TestCase):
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
        self.sid = self.container.start_session.execute(StartSessionCommand(title="Proyeccion")).session_id

    def tearDown(self):
        self.container.shutdown()

    def test_whiteboard_session_has_nothing_to_project(self):
        with TestClient(create_app(container=self.container)) as client:
            d = client.get(f"/api/teacher/sessions/{self.sid}/projection").json()
            self.assertTrue(d["active"])
            self.assertFalse(d["has_slides"])

    def test_slide_and_pointer_follow_the_teacher(self):
        self.container.load_deck.execute(
            LoadDeckCommand(session_id=SessionId(self.sid), deck_id="deck", slide_count=3))
        with TestClient(create_app(container=self.container)) as client:
            base = f"/api/teacher/sessions/{self.sid}"
            client.post(f"{base}/slide", json={"delta": 1})
            client.post(f"{base}/pointer", json={"x": 0.25, "y": 0.75})
            d = client.get(f"{base}/projection").json()
            self.assertTrue(d["has_slides"])
            self.assertEqual((d["deck"], d["index"], d["count"]), ("deck", 1, 3))
            self.assertEqual((d["pointer"]["x"], d["pointer"]["y"]), (0.25, 0.75))
            self.assertIsNone(d["click"])  # moverse no es hacer clic
            # Un clic (desde la proyeccion, quiza en otro equipo) queda para /profesor.
            client.post(f"{base}/pointer", json={"x": 0.4, "y": 0.6, "click": True})
            clic = client.get(f"{base}/projection").json()["click"]
            self.assertEqual((clic["x"], clic["y"]), (0.4, 0.6))
            # Al cambiar de diapositiva el puntero y el clic anteriores dejan de mostrarse.
            client.post(f"{base}/slide", json={"delta": 1})
            d = client.get(f"{base}/projection").json()
            self.assertIsNone(d["pointer"])
            self.assertIsNone(d["click"])

    def test_projection_page_has_nothing_private(self):
        with TestClient(create_app(container=self.container)) as client:
            r = client.get("/proyeccion")
            self.assertEqual(r.status_code, 200)
            for pagina in ("/proyeccion", "/profesor", "/revision"):
                self.assertEqual(client.get(pagina).headers["cache-control"], "no-cache")
            self.assertIn("pointFromMouse", r.text)  # la version que escucha al raton
            # Ninguna llamada a las rutas con avisos, chat o aclaraciones.
            for privado in ("/feedback", "/events/", "/clarification", "/evidence", "/conversation"):
                self.assertNotIn(privado, r.text)
            d = client.get(f"/api/teacher/sessions/{self.sid}/projection").json()
            self.assertEqual(set(d), {"session_id", "active", "has_slides", "deck", "index",
                                      "count", "label", "pointer", "click"})


class OpenClassesTests(ProjectionTests):
    def test_starting_a_class_ends_the_ones_left_open(self):
        viejas = [self.sid, self.container.start_session.execute(StartSessionCommand(title="Otra")).session_id]
        with TestClient(create_app(container=self.container)) as client:
            nueva = client.post("/api/teacher/sessions", json={"title": "Hoy"}).json()["session_id"]
            activas = [s["session_id"] for s in client.get("/api/classroom/sessions").json()["sessions"]]
            self.assertEqual(activas, [nueva])
            for vieja in viejas:
                self.assertFalse(client.get(f"/api/teacher/sessions/{vieja}/projection").json()["active"])
            # Siguen en Revision, con sus datos, como clases terminadas.
            listado = {s["session_id"]: s["active"] for s in client.get("/api/evidence/sessions").json()["sessions"]}
            self.assertEqual({k: listado[k] for k in viejas}, {k: False for k in viejas})

    def test_startup_cleanup_ends_every_open_class(self):
        from cognitive_agent.adapters.inbound.http.teacher_router import finalizar_clases_abiertas
        self.container.start_session.execute(StartSessionCommand(title="Otra"))
        self.assertEqual(finalizar_clases_abiertas(self.container, "prueba"), 2)
        self.assertEqual(self.container.sessions.list_active(), [])
        self.assertEqual(finalizar_clases_abiertas(self.container, "prueba"), 0)


class HighResolutionSlideTests(unittest.TestCase):
    def test_projector_version_is_sharper_and_normal_one_unchanged(self):
        import tempfile
        import fitz
        from cognitive_agent.adapters.outbound.documents.pymupdf_source import PyMuPdfDocumentSource
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "clase.pdf"
            doc = fitz.open(); doc.new_page(width=960, height=540); doc.save(pdf); doc.close()
            fuente = PyMuPdfDocumentSource()
            normal = fitz.Pixmap(fuente.render_slide(pdf, 0))
            hd = fitz.Pixmap(fuente.render_slide(pdf, 0, scale=3.0))
            self.assertEqual(normal.width, round(960 * 1.6))
            self.assertEqual(hd.width, 960 * 3)
            # La cache distingue ambas versiones.
            self.assertEqual(fitz.Pixmap(fuente.render_slide(pdf, 0)).width, normal.width)


if __name__ == "__main__":
    unittest.main()
