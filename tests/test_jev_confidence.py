from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.outbound.events import event_to_dict
from cognitive_agent.adapters.outbound.persistence.serialization import (
    clarification_from_dict,
    clarification_to_dict,
)
from cognitive_agent.domain.entities.clarification import Clarification
from cognitive_agent.domain.events import ClarificationReady
from cognitive_agent.domain.value_objects.identifiers import DeckId, SessionId, SlideIdentifier


class JevConfidenceTests(unittest.TestCase):
    def test_probability_survives_persistence_and_ready_event(self) -> None:
        now = datetime(2026, 9, 30, tzinfo=timezone.utc)
        session_id = SessionId("session")
        slide = SlideIdentifier(DeckId("deck"), 0)
        pending = Clarification.requested(
            session_id=session_id,
            slide=slide,
            trigger_fragment="Aquí vemos la frecuencia de enero",
            description_used="",
            jev_probability=0.873,
            at=now,
        )
        restored = clarification_from_dict(clarification_to_dict(pending))
        ready = restored.succeed("Enero tiene una frecuencia de 15 estudiantes.", at=now)
        event = ClarificationReady(
            occurred_at=now,
            session_id=session_id,
            clarification_id=ready.clarification_id,
            slide=slide,
            text=ready.text,
            jev_probability=ready.jev_probability,
        )

        self.assertEqual(event_to_dict(event)["jev_probability"], 0.873)
        self.assertEqual(ready.text, "Enero tiene una frecuencia de 15 estudiantes.")

    def test_older_clarifications_without_jev_probability_remain_readable(self) -> None:
        now = datetime(2026, 9, 30, tzinfo=timezone.utc)
        pending = Clarification.requested(
            session_id=SessionId("session"),
            slide=SlideIdentifier(DeckId("deck"), 0),
            trigger_fragment="Aquí",
            description_used="",
            at=now,
        )
        stored = clarification_to_dict(pending)
        stored.pop("jev_probability")

        self.assertIsNone(clarification_from_dict(stored).jev_probability)

    def test_nimble_probability_survives_persistence_and_ready_event(self) -> None:
        now = datetime(2026, 10, 1, tzinfo=timezone.utc)
        session_id = SessionId("session")
        slide = SlideIdentifier(DeckId("deck"), 0)
        pending = Clarification.requested(
            session_id=session_id,
            slide=slide,
            trigger_fragment="Aquí vemos el mes más frecuente",
            description_used="",
            classifier_backend="nimble",
            classifier_probability=0.91,
            at=now,
        )
        restored = clarification_from_dict(clarification_to_dict(pending))
        ready = restored.succeed("Enero es el mes más frecuente.", at=now)
        event = ClarificationReady(
            occurred_at=now,
            session_id=session_id,
            clarification_id=ready.clarification_id,
            slide=slide,
            text=ready.text,
            classifier_backend=ready.classifier_backend,
            classifier_probability=ready.classifier_probability,
        )

        payload = event_to_dict(event)
        self.assertEqual(payload["classifier_backend"], "nimble")
        self.assertEqual(payload["classifier_probability"], 0.91)
        self.assertIsNone(ready.jev_probability)


if __name__ == "__main__":
    unittest.main()
