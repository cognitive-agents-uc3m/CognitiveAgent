from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.outbound.classification import (
    JevDeicticClassifier,
    NimbleDeicticClassifier,
    RulesThenClassifierDeicticDetector,
)
from cognitive_agent.adapters.outbound.llm.detector import RuleBasedDeicticDetector
from cognitive_agent.application.ports.outbound.classification import DeicticClassification
from cognitive_agent.domain.services.deictic_detection_service import DeicticDetectionService
from cognitive_agent.domain.value_objects.subject import Subject
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container


class _Response:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")


class JevClassifierTests(unittest.TestCase):
    @patch("cognitive_agent.adapters.outbound.classification.urlopen")
    def test_sends_current_expression_and_limited_context(self, urlopen_mock) -> None:
        urlopen_mock.return_value = _Response(
            {
                "model": "jev-1.13.0",
                "answers": {
                    "needs_clarification": {"type": "noul", "noul": 0.82}
                },
            }
        )
        classifier = JevDeicticClassifier(api_key="secret", threshold=0.6)

        result = classifier.classify(
            "Aquí podéis ver esta gráfica",
            subject=Subject.STATISTICS,
            context="Estamos comparando las frecuencias por mes.",
            expression="Aquí",
        )

        self.assertTrue(result.needs_clarification)
        self.assertEqual(result.probability, 0.82)
        request = urlopen_mock.call_args.args[0]
        sent = json.loads(request.data.decode("utf-8"))
        self.assertEqual(sent["model"], "jev-latest")
        self.assertEqual(
            sent["state"]["current_utterance"],
            "Aquí podéis ver esta gráfica",
        )
        self.assertEqual(sent["state"]["detected_deictic_expression"], "Aquí")
        self.assertEqual(
            sent["state"]["recent_context"],
            "Estamos comparando las frecuencias por mes.",
        )
        question = sent["questions"]["needs_clarification"]
        self.assertEqual(question["type"], "noul")
        self.assertTrue(question["instructions"].strip())
        self.assertEqual(set(question["criteria"]), {"true", "false"})
        self.assertTrue(all(value.strip() for value in question["criteria"].values()))
        self.assertEqual(request.headers["Authorization"], "Bearer secret")

    def test_rules_pass_expression_and_context_to_second_filter(self) -> None:
        calls = []

        class _RecordingClassifier:
            name = "jev"
            is_available = True

            def classify(self, text, *, subject, context="", expression=""):
                calls.append((text, subject, context, expression))
                return DeicticClassification(True, 0.9, 0.5, "fake-jev")

        detector = RulesThenClassifierDeicticDetector(
            rules=RuleBasedDeicticDetector(
                DeicticDetectionService(suppressors=(), min_confidence=0.5)
            ),
            classifier=_RecordingClassifier(),
        )

        result = detector.detect(
            "Aquí podéis ver la tabla",
            subject=Subject.STATISTICS,
            context="Estamos estudiando frecuencias.",
        )

        self.assertTrue(result.detected)
        self.assertEqual(
            calls,
            [
                (
                    "Aquí podéis ver la tabla",
                    Subject.STATISTICS,
                    "Estamos estudiando frecuencias.",
                    "Aquí",
                )
            ],
        )

    def test_mathematical_expression_is_forwarded_to_jev_without_overriding_its_decision(self) -> None:
        from unittest.mock import Mock
        classifier = Mock(name="classifier")
        classifier.name = "jev"
        classifier.classify.return_value = DeicticClassification(False, 0.2, 0.5, "fake-jev")
        detector = RulesThenClassifierDeicticDetector(
            rules=RuleBasedDeicticDetector(DeicticDetectionService(suppressors=())),
            classifier=classifier,
        )
        text = "Esta expresión define la probabilidad condicionada de A sabiendo que ha ocurrido B."
        result = detector.detect(text, subject=Subject.STATISTICS)
        self.assertEqual(classifier.classify.call_args.kwargs["expression"], "Esta expresión")
        self.assertFalse(result.detected)
        self.assertEqual(result.decision_probability, 0.2)

    @patch("cognitive_agent.adapters.outbound.classification.urlopen")
    def test_nimble_uses_short_question_without_api_key(self, urlopen_mock) -> None:
        urlopen_mock.return_value = _Response({
            "model": "nimble:9b-q4_K_M",
            "answers": {"needs_clarification": {"type": "noul", "noul": 0.87}},
        })
        classifier = NimbleDeicticClassifier(
            base_url="http://localhost:11434", threshold=0.6,
        )

        result = classifier.classify(
            "Aquí podemos ver cuál es la frecuencia de enero",
            subject=Subject.STATISTICS,
            context="Hablamos de meses de nacimiento.",
            expression="Aquí",
        )

        request = urlopen_mock.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.full_url, "http://localhost:11434/v1/systemone")
        self.assertEqual(payload["model"], "nimble:9b-q4_K_M")
        question = payload["questions"]["needs_clarification"]
        self.assertLess(len(question["instructions"]), 700)
        self.assertIn("mes con frecuencia 10", question["instructions"])
        self.assertEqual(payload["state"]["detected_deictic_expression"], "Aquí")
        self.assertIn("frecuencia de enero", payload["questions"]["needs_clarification"]["criteria"]["true"])
        self.assertTrue(result.needs_clarification)
        self.assertEqual(result.probability, 0.87)

    def test_backend_switch_builds_nimble_without_jev_key(self) -> None:
        root = Path(__file__).resolve().parents[1]
        settings = load_settings(
            root=root,
            overrides={
                "persistence": {"backend": "memory"},
                "llm": {
                    "provider": "fake", "detection_provider": "fake",
                    "clarification_provider": "fake", "notes_provider": "fake",
                    "deixis_provider": "fake",
                },
                "stt": {"provider": "fake"},
                "deixis": {
                    "detector": "rules_then_classifier",
                    "classifier_backend": "nimble",
                },
                "telemetry": {"enabled": False, "sink": "null"},
            },
        )

        with patch.dict(os.environ, {"JEV_API_KEY": "", "TYPESAFE_API_KEY": ""}):
            self.assertNotIn("Falta JEV_API_KEY para utilizar JEV.", settings.validate())
            container = build_container(settings)
            try:
                self.assertIsInstance(container.deictic_classifier, NimbleDeicticClassifier)
                self.assertEqual(container.detector.name, "rules_then_nimble")
            finally:
                container.shutdown()

    def test_backend_switch_builds_jev_without_loading_trained_artifact(self) -> None:
        root = Path(__file__).resolve().parents[1]
        settings = load_settings(
            root=root,
            overrides={
                "persistence": {"backend": "memory"},
                "llm": {
                    "provider": "fake",
                    "detection_provider": "fake",
                    "clarification_provider": "fake",
                    "notes_provider": "fake",
                    "deixis_provider": "fake",
                },
                "stt": {"provider": "fake"},
                "deixis": {
                    "detector": "rules_then_classifier",
                    "classifier_backend": "jev",
                },
                "telemetry": {"enabled": False, "sink": "null"},
            },
        )

        with patch.dict(os.environ, {"JEV_API_KEY": "secret"}):
            container = build_container(settings)
            try:
                self.assertIsInstance(container.deictic_classifier, JevDeicticClassifier)
                self.assertEqual(container.detector.name, "rules_then_jev")
            finally:
                container.shutdown()


if __name__ == "__main__":
    unittest.main()
