from __future__ import annotations

import io
import json
import sys
import tempfile
import time
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.inbound.gradio.student_app import StudentUiAdapter
from cognitive_agent.adapters.outbound.events import InProcessEventBus
from cognitive_agent.adapters.outbound.evidence import EvidenceLog, anonimo, build_summary
from cognitive_agent.application.dto import LoadDeckCommand, StartSessionCommand

from cognitive_agent.domain.events import ClarificationReady, NotesUpdated
from cognitive_agent.domain.value_objects.identifiers import DeckId, SessionId, SlideIdentifier
from cognitive_agent.domain.value_objects.slide_description import DescriptionFormat, SlideDescription
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container


class EvidenceLogTests(unittest.TestCase):
    def test_file_log_is_shared_between_processes(self):
        with tempfile.TemporaryDirectory() as tmp:
            EvidenceLog(Path(tmp)).record("s1", "alumno", action="conectado", student="a")
            otro = EvidenceLog(Path(tmp))
            self.assertEqual([r["action"] for r in otro.records("s1")], ["conectado"])
            self.assertEqual(otro.records("otra"), [])

    def test_bus_events_are_recorded_except_notes(self):
        bus, log = InProcessEventBus(), EvidenceLog(None)
        log.attach(bus)
        ahora = datetime.now(timezone.utc)
        bus.publish(ClarificationReady(occurred_at=ahora, session_id=SessionId("s1"), text="Hola"))
        bus.publish(NotesUpdated(occurred_at=ahora, session_id=SessionId("s1"), entry_count=3))
        registros = log.records("s1")
        self.assertEqual([r["name"] for r in registros], ["ClarificationReady"])
        self.assertAlmostEqual(registros[0]["at"], ahora.timestamp())


def _aclaracion(cid, *, pedida, completada, status="ready", prompt="clarification"):
    return SimpleNamespace(
        clarification_id=SimpleNamespace(value=cid), status=SimpleNamespace(value=status),
        slide=SimpleNamespace(number=2), trigger_fragment="Aquí está la clase",
        trigger_expression=SimpleNamespace(surface="Aquí"), text="Es la clase Usuario.", error="",
        model="gemini-3.8-flash", input_tokens=100, output_tokens=10, jev_probability=0.8,
        requested_at=pedida, completed_at=completada, latency_ms=1500,
        prompt_ref=SimpleNamespace(name=prompt),
    )


class SummaryTests(unittest.TestCase):
    def test_stage_latencies_and_delivery(self):
        t0 = datetime(2026, 11, 12, 10, 0, tzinfo=timezone.utc)
        base = t0.timestamp()
        sesion = SimpleNamespace(session_id=SessionId("s1"), title="POO", started_at=t0,
                                 ended_at=t0 + timedelta(minutes=50), deck=None, slide_count=0,
                                 has_deck=False)
        registros = [
            {"at": base, "kind": "frase", "source": "voz", "text": "Aquí está la clase",
             "detected": True, "clarification_id": "c1", "client_ended_at": base - 0.2,
             "received_at": base, "processed_at": base + 0.7},
            {"at": base + 1, "kind": "frase", "source": "voz", "text": "Buenos días",
             "detected": False, "received_at": base + 1, "processed_at": base + 1.5},
            {"at": base + 3.5, "kind": "alumno", "action": "aclaracion_recibida",
             "student": "aaa", "clarification_id": "c1"},
            {"at": base + 4, "kind": "alumno", "action": "aclaracion_recibida",
             "student": "bbb", "clarification_id": "c1"},
            {"at": base + 9, "kind": "alumno", "action": "no_entendi", "student": "bbb",
             "clarification_id": "c1"},
        ]
        fotos = [{"id": "f" * 32, "clarification_id": "c1", "capture_ms": 300, "latency_ms": 1800,
                  "images": ["gemini-0.jpg"], "prompt": "Mira la foto"}]
        d = build_summary(
            session=sesion, records=registros, snapshots=fotos,
            clarifications=[_aclaracion("c1", pedida=t0 + timedelta(seconds=0.7),
                                        completada=t0 + timedelta(seconds=3))],
            feedback=[{"clarification_id": "c1", "count": 1}],
        )
        fila = d["clarifications"][0]
        self.assertEqual(fila["mode"], "pizarra")
        self.assertEqual(fila["envio_audio_ms"], 200)
        self.assertEqual(fila["transcripcion_deteccion_ms"], 700)
        self.assertEqual(fila["captura_foto_ms"], 300)
        self.assertEqual(fila["modelo_ms"], 1800)
        self.assertEqual(fila["generacion_ms"], 2300)
        self.assertEqual(fila["entrega_alumno_ms"], 500)  # el primer alumno que la recibe
        self.assertEqual(fila["total_ms"], 3700)
        self.assertEqual(fila["prompt"], "Mira la foto")
        self.assertEqual(fila["no_entendi"], 1)
        self.assertEqual(d["counts"]["alumnos"], 2)
        self.assertEqual(d["counts"]["frases"], 2)
        self.assertEqual(d["latency"]["transcripcion_deteccion_ms"]["n"], 2)
        self.assertEqual({a["student"] for a in d["student_actions"]}, {"Alumno 1", "Alumno 2"})
        self.assertEqual(d["session"]["duration_seconds"], 3000)


class StudentEvidenceTests(unittest.TestCase):
    def test_delivery_is_logged_once_per_student(self):
        log = EvidenceLog(None)
        ui = StudentUiAdapter(SimpleNamespace(evidence=log), SessionId("s1"))
        for _ in range(3):
            ui.note_delivery("navegador-1", "c1")
        ui.note_delivery("navegador-2", "c1")
        registros = log.records("s1")
        self.assertEqual(len(registros), 2)
        self.assertEqual(registros[0]["student"], anonimo("navegador-1"))
        self.assertNotIn("navegador-1", json.dumps(registros))


class EvidenceEndpointTests(unittest.TestCase):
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
        vista = self.container.start_session.execute(StartSessionCommand(title="Evidencias"))
        self.sid = vista.session_id
        self.container.load_deck.execute(
            LoadDeckCommand(session_id=SessionId(self.sid), deck_id="deck", slide_count=1))
        self.container.descriptions.save(SlideDescription(
            slide=SlideIdentifier(DeckId("deck"), 0),
            content="Diagrama de clases con la clase Usuario.", fmt=DescriptionFormat.TEXT))

    def tearDown(self):
        self.container.shutdown()

    def test_summary_and_zip_after_a_clarification(self):
        from fastapi.testclient import TestClient
        from cognitive_agent.adapters.inbound.http.app import create_app
        with TestClient(create_app(container=self.container)) as client:
            r = client.post(f"/api/teacher/sessions/{self.sid}/transcript",
                            json={"text": "Aquí tenéis la clase Usuario"})
            cid = r.json()["clarification_id"]
            self.assertTrue(cid)
            for _ in range(100):
                c = self.container.clarifications.latest_for_session(SessionId(self.sid))
                if c and c.status.is_terminal:
                    break
                time.sleep(0.05)
            StudentUiAdapter(self.container, SessionId(self.sid)).note_delivery("nav", cid)
            client.post(f"/api/evidence/sessions/{self.sid}/teacher",
                        json={"action": "microfono_activado", "detail": "USB"})

            listado = client.get("/api/evidence/sessions").json()["sessions"]
            self.assertIn(self.sid, [s["session_id"] for s in listado])
            d = client.get(f"/api/evidence/sessions/{self.sid}").json()
            fila = d["clarifications"][0]
            self.assertEqual(fila["mode"], "diapositiva")
            self.assertIn("Aquí tenéis la clase Usuario", fila["prompt"])
            self.assertIsNotNone(fila["transcripcion_deteccion_ms"])
            self.assertIsNotNone(fila["entrega_alumno_ms"])
            self.assertEqual(d["counts"]["frases_con_deixis"], 1)

            z = client.get(f"/api/evidence/sessions/{self.sid}/export")
            self.assertEqual(z.status_code, 200)
            nombres = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
            for esperado in ("LEEME.txt", "resumen.json", "latencias.csv", "frases.csv",
                             "interacciones_alumno.csv", "conversacion.txt", "registro.jsonl"):
                self.assertIn(esperado, nombres)
            self.assertTrue(any(n.startswith("prompts/") for n in nombres))
            self.assertEqual(client.post(f"/api/evidence/sessions/{self.sid}/teacher",
                                         json={"action": "borrar_todo"}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
