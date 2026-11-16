from __future__ import annotations

import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw

from cognitive_agent.adapters.outbound.llm.base import ChatResponse
from cognitive_agent.adapters.outbound.llm.detector import RuleBasedDeicticDetector
from modulo_pizarra.pizarra import (
    BoardPointer,
    WhiteboardClarifier,
    WhiteboardError,
    _perspective_coefficients,
    describe_position,
    rectify_board,
    validate_corners,
    whiteboard_applies,
)

# Pizarra alineada con los ejes: (50,40)-(350,240) en una imagen de 400x300.
_CORNERS = ((50.0, 40.0), (350.0, 40.0), (350.0, 240.0), (50.0, 240.0))


def _frame(mark: tuple[int, int] | None = None) -> Image.Image:
    image = Image.new("RGB", (400, 300), (40, 40, 40))
    draw = ImageDraw.Draw(image)
    draw.rectangle((50, 40, 350, 240), fill=(250, 250, 250))
    if mark:
        x, y = mark
        draw.rectangle((x - 4, y - 4, x + 4, y + 4), fill=(255, 0, 0))
    return image


def _jpeg(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=95)
    return buffer.getvalue()


class _FakeVision:
    model_id = "fake-vision"

    def __init__(self, text: str = "La derivada es tres x al cuadrado más dos x.") -> None:
        self.text = text
        self.calls: list[dict] = []

    def describe_images(self, *, system, prompt, images, mime_type="image/jpeg"):
        self.calls.append({"system": system, "prompt": prompt, "images": list(images)})
        return ChatResponse(text=self.text, model=self.model_id, input_tokens=10, output_tokens=5)


class RectificationTests(unittest.TestCase):
    def test_coefficients_map_output_corners_to_calibrated_corners(self) -> None:
        corners = ((112.0, 80.0), (510.0, 60.0), (560.0, 400.0), (90.0, 380.0))
        a, b, c, d, e, f, g, h = _perspective_coefficients(corners, 800, 600)
        for (x, y), (u, v) in zip(((0, 0), (800, 0), (800, 600), (0, 600)), corners):
            w = g * x + h * y + 1
            self.assertAlmostEqual((a * x + b * y + c) / w, u, places=6)
            self.assertAlmostEqual((d * x + e * y + f) / w, v, places=6)

    def test_rectified_board_keeps_marks_at_normalized_position(self) -> None:
        board = rectify_board(_frame(mark=(275, 190)), _CORNERS)

        self.assertEqual(board.size, (300, 200))
        red, green, blue = board.getpixel((225, 150))  # (0.75, 0.75) de la pizarra
        self.assertGreater(red, 200)
        self.assertLess(green, 80)
        self.assertLess(blue, 80)

    def test_invalid_corner_order_is_rejected(self) -> None:
        with self.assertRaises(WhiteboardError):
            validate_corners(tuple(reversed(_CORNERS)), (400, 300))

    def test_corners_outside_the_frame_are_rejected(self) -> None:
        with self.assertRaises(WhiteboardError):
            validate_corners(((50, 40), (900, 40), (900, 240), (50, 240)), (400, 300))


class PositionTests(unittest.TestCase):
    def test_describes_board_regions(self) -> None:
        self.assertEqual(describe_position(BoardPointer(0.1, 0.1)), "la zona superior izquierda de la pizarra")
        self.assertEqual(describe_position(BoardPointer(0.5, 0.9)), "la zona inferior central de la pizarra")
        self.assertEqual(
            describe_position(BoardPointer(0.9, 0.5)), "el lado derecho de la pizarra, a media altura"
        )
        self.assertEqual(describe_position(BoardPointer(0.5, 0.5)), "el centro de la pizarra")

    def test_pointer_far_outside_the_board_is_rejected(self) -> None:
        with self.assertRaises(WhiteboardError):
            BoardPointer(1.4, 0.5)

    def test_whiteboard_only_without_pdf_and_with_calibration(self) -> None:
        self.assertTrue(whiteboard_applies(pdf_loaded=False, calibrated=True))
        self.assertFalse(whiteboard_applies(pdf_loaded=True, calibrated=True))
        self.assertFalse(whiteboard_applies(pdf_loaded=False, calibrated=False))


class ClarifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.vision = _FakeVision()
        self.clarifier = WhiteboardClarifier(
            detector=RuleBasedDeicticDetector(), vision=self.vision, max_words=30
        )
        self.frame = _jpeg(_frame(mark=(275, 190)))

    def test_without_deixis_gemini_is_not_called(self) -> None:
        result = self.clarifier.clarify(
            frame=self.frame, corners=_CORNERS, utterance="Mañana empezamos el tema cinco"
        )

        self.assertFalse(result.detection.detected)
        self.assertTrue(result.skipped)
        self.assertEqual(self.vision.calls, [])

    def test_gesture_pointer_sends_marked_board_and_zoom(self) -> None:
        result = self.clarifier.clarify(
            frame=self.frame,
            corners=_CORNERS,
            utterance="Esto de aquí es la derivada",
            pointer=BoardPointer(0.75, 0.75, source="gesture"),
        )

        self.assertEqual(result.text, "La derivada es tres x al cuadrado más dos x.")
        call = self.vision.calls[0]
        self.assertEqual(len(call["images"]), 2)
        self.assertIn("la zona inferior derecha de la pizarra", call["prompt"])
        self.assertIn("posición aproximada", call["prompt"])
        self.assertIn("Esto de aquí es la derivada", call["prompt"])
        self.assertNotIn("{", call["prompt"])
        self.assertIn("30", call["system"])

    def test_manual_pointer_is_reported_as_reliable(self) -> None:
        self.clarifier.clarify(
            frame=self.frame,
            corners=_CORNERS,
            utterance="Fijaos en esta flecha",
            pointer=BoardPointer(0.2, 0.3, source="manual"),
        )

        self.assertIn("marcada a mano", self.vision.calls[0]["prompt"])

    def test_without_pointer_only_the_board_is_sent(self) -> None:
        self.clarifier.clarify(frame=self.frame, corners=_CORNERS, utterance="Mirad esta fórmula")

        call = self.vision.calls[0]
        self.assertEqual(len(call["images"]), 1)
        self.assertIn("No se ha detectado hacia dónde apunta", call["prompt"])

    def test_force_calls_gemini_without_deixis(self) -> None:
        result = self.clarifier.clarify(
            frame=self.frame, corners=_CORNERS, utterance="La derivada", force=True
        )

        self.assertEqual(len(self.vision.calls), 1)
        self.assertIn("aclaración forzada", self.vision.calls[0]["prompt"])
        self.assertTrue(result.text)

    def test_invalid_image_is_rejected(self) -> None:
        with self.assertRaises(WhiteboardError):
            self.clarifier.clarify(frame=b"no es una imagen", corners=_CORNERS, utterance="Mirad esto")


class EndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        from fastapi.testclient import TestClient

        from modulo_pizarra.app import create_app

        self.vision = _FakeVision()
        clarifier = WhiteboardClarifier(detector=RuleBasedDeicticDetector(), vision=self.vision)
        self.client = TestClient(create_app(clarifier, info={"modelo": "fake", "detector": "rules"}))
        self.files = {"frame": ("pizarra.jpg", _jpeg(_frame()), "image/jpeg")}
        self.corners = json.dumps([{"x": x, "y": y} for x, y in _CORNERS])

    def test_returns_clarification_and_images(self) -> None:
        response = self.client.post(
            "/api/aclarar",
            files=self.files,
            data={
                "corners": self.corners,
                "utterance": "Esto de aquí es la derivada",
                "pointer": json.dumps({"x": 0.5, "y": 0.5, "source": "gesture"}),
            },
        )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertTrue(body["detected"])
        self.assertEqual(body["clarification"], "La derivada es tres x al cuadrado más dos x.")
        self.assertEqual(len(body["images"]), 2)
        self.assertTrue(body["images"][0].startswith("data:image/jpeg;base64,"))

    def test_bad_calibration_returns_422(self) -> None:
        response = self.client.post(
            "/api/aclarar",
            files=self.files,
            data={"corners": json.dumps([{"x": 0, "y": 0}]), "utterance": "Mirad esto"},
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.vision.calls, [])

    def test_serves_the_page_and_the_shared_gesture_modules(self) -> None:
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/static/pizarra.js").status_code, 200)
        self.assertEqual(self.client.get("/web/gesture_calibration.js").status_code, 200)
        self.assertEqual(self.client.get("/web/gestos/grounding/grounding.js").status_code, 200)


if __name__ == "__main__":
    unittest.main()
