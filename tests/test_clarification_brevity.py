from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.outbound.prompts import FileSystemPromptRepository
from cognitive_agent.domain.services.clarification_validator import ClarificationValidator


class ClarificationBrevityTests(unittest.TestCase):
    def test_active_prompt_prioritises_the_missing_answer(self) -> None:
        root = Path(__file__).resolve().parents[1]
        prompts = FileSystemPromptRepository(
            root=root / "prompts",
            registry_path=root / "prompts" / "registry.yaml",
        )

        rendered = prompts.render(
            "clarification",
            variables={
                "MAX_WORDS": "30",
                "DEICTIC_EXPRESSION": "Aqui",
                "VISUAL_FOCUS": "tabla",
                "POINTED_ELEMENT": "sin puntero",
                "SPEAKER_UTTERANCE": "Aqui podemos ver cual es lo mas frecuente",
                "SLIDE_DESCRIPTION": "Enero: 15; febrero: 5",
                "RECENT_CONTEXT": "sin contexto previo",
                "SLIDE_NUMBER": "1",
                "SLIDE_COUNT": "1",
            },
        )

        self.assertEqual(rendered.ref.version, "v3")
        self.assertIn("Da primero la respuesta que faltaba", rendered.system)
        self.assertIn("No copies titulos largos", rendered.system)
        self.assertIn("Enero es el mes mas frecuente", rendered.system)

    def test_validator_removes_visual_container_introduction(self) -> None:
        raw = (
            "La «Tabla de frecuencias absolutas y relativas por mes de nacimiento» "
            "muestra que Enero es el mes más frecuente, con una frecuencia de 15 "
            "estudiantes y una frecuencia relativa de 0,1579."
        )

        result = ClarificationValidator(max_words=30).validate(raw)

        self.assertTrue(result.is_valid)
        self.assertTrue(result.preface_removed)
        self.assertEqual(
            result.text,
            "Enero es el mes más frecuente, con una frecuencia de 15 estudiantes "
            "y una frecuencia relativa de 0,1579.",
        )


if __name__ == "__main__":
    unittest.main()
