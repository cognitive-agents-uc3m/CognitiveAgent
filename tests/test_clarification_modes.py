from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.outbound.whiteboard import ModeRoutingClarificationGenerator


class Recorder:
    def __init__(self, name):
        self.name = name

    def generate(self, context):
        return self.name


class ClarificationModeTests(unittest.TestCase):
    def setUp(self):
        self.router = ModeRoutingClarificationGenerator(Recorder("pdf"), Recorder("foto"))

    def test_slide_with_description_uses_pdf_flow(self):
        self.assertEqual(self.router.generate(SimpleNamespace(slide_description="<p>UML</p>")), "pdf")

    def test_missing_description_uses_photo_flow(self):
        self.assertEqual(self.router.generate(SimpleNamespace(slide_description="")), "foto")


if __name__ == "__main__":
    unittest.main()
