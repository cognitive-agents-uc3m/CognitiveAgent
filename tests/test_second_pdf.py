from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

from cognitive_agent.adapters.inbound.http.app import create_app
from cognitive_agent.application.dto import StartSessionCommand
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container


def _pdf(color: tuple[float, float, float], paginas: int) -> bytes:
    import fitz
    doc = fitz.open()
    for _ in range(paginas):
        pagina = doc.new_page(width=320, height=180)
        pagina.draw_rect(pagina.rect, color=color, fill=color)
    datos = doc.tobytes()
    doc.close()
    return datos


def _color_central(png: bytes) -> tuple[int, int, int]:
    from PIL import Image
    imagen = Image.open(io.BytesIO(png)).convert("RGB")
    return imagen.getpixel((imagen.width // 2, imagen.height // 2))


class SecondPdfTests(unittest.TestCase):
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
        self.sid = self.container.start_session.execute(StartSessionCommand(title="Dos PDF")).session_id

    def tearDown(self):
        self.container.shutdown()

    def test_second_pdf_shows_its_own_slides(self):
        if self.container.documents is None:
            self.skipTest("PyMuPDF no disponible")
        base = f"/api/teacher/sessions/{self.sid}"
        with TestClient(create_app(container=self.container)) as client:
            primero = client.post(f"{base}/deck/upload",
                                  files={"file": ("tema1.pdf", _pdf((1, 0, 0), 2), "application/pdf")})
            self.assertEqual(primero.status_code, 200)
            for hd in ("", "?hd=1"):
                self.assertEqual(_color_central(client.get(f"{base}/slide/image{hd}").content), (255, 0, 0))
            segundo = client.post(f"{base}/deck/upload",
                                  files={"file": ("tema2.pdf", _pdf((0, 0, 1), 3), "application/pdf")})
            self.assertEqual(segundo.status_code, 200)
            self.assertNotEqual(primero.json()["deck_id"], segundo.json()["deck_id"])
            for hd in ("", "?hd=1"):
                self.assertEqual(_color_central(client.get(f"{base}/slide/image{hd}").content), (0, 0, 255),
                                 f"imagen{hd or ' normal'} del PDF anterior")
            estado = client.get(f"{base}/projection").json()
            self.assertEqual((estado["deck"], estado["index"], estado["count"]),
                             (segundo.json()["deck_id"], 0, 3))


if __name__ == "__main__":
    unittest.main()
