from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi import HTTPException

from cognitive_agent.adapters.inbound.http.teacher_router import update_pointer
from cognitive_agent.adapters.outbound.persistence.serialization import (
    session_from_dict,
    session_to_dict,
)
from cognitive_agent.application.dto import (
    LoadDeckCommand,
    StartSessionCommand,
    TranscriptFragmentCommand,
)
from cognitive_agent.domain.entities.classroom_session import ClassroomSession
from cognitive_agent.domain.entities.slide import Deck
from cognitive_agent.domain.value_objects.identifiers import (
    ClarificationId,
    DeckId,
    SessionId,
    SlideIdentifier,
)
from cognitive_agent.domain.value_objects.slide_description import (
    DescriptionFormat,
    SlideDescription,
)
from cognitive_agent.domain.value_objects.subject import Subject
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.dependency_injection.container import build_container

_HTML = (
    '<section data-bbox="0,0,1,1" data-bbox-source="page">'
    '<h2 data-bbox="0.1,0.05,0.9,0.2" data-bbox-source="text">Frecuencias</h2>'
    '<table data-bbox="0.1,0.3,0.9,0.9" data-bbox-source="model-id" data-element-id="v1">'
    "<caption>Nacimientos por mes</caption><tr><td>Enero</td><td>15</td></tr></table>"
    "</section>"
)


class _JsonRequest:
    def __init__(self, body) -> None:
        self._body = body

    async def json(self):
        return self._body


class GesturePointerDomainTests(unittest.TestCase):
    def test_gesture_source_survives_serialization(self) -> None:
        now = datetime.now(timezone.utc)
        session = ClassroomSession.start(subject=Subject.GENERIC, at=now)
        session.load_deck(Deck(deck_id=DeckId("deck"), slide_count=2))
        session.point_at(0.4, 0.6, at=now, source="gesture")

        restored = session_from_dict(session_to_dict(session))

        self.assertEqual(restored.pointer.source, "gesture")
        self.assertTrue(restored.pointer.is_approximate)

    def test_legacy_pointer_without_source_is_mouse(self) -> None:
        now = datetime.now(timezone.utc)
        session = ClassroomSession.start(subject=Subject.GENERIC, at=now)
        session.load_deck(Deck(deck_id=DeckId("deck"), slide_count=1))
        session.point_at(0.4, 0.6, at=now)
        data = session_to_dict(session)
        del data["pointer"]["source"]

        self.assertEqual(session_from_dict(data).pointer.source, "mouse")

    def test_unknown_source_is_rejected(self) -> None:
        now = datetime.now(timezone.utc)
        session = ClassroomSession.start(subject=Subject.GENERIC, at=now)
        session.load_deck(Deck(deck_id=DeckId("deck"), slide_count=1))
        with self.assertRaises(ValueError):
            session.point_at(0.4, 0.6, at=now, source="laser")


class GesturePointerFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        settings = load_settings(
            root=Path(__file__).resolve().parents[1],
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
                "deixis": {"detector": "rules"},
                "telemetry": {"enabled": False, "sink": "null"},
            },
        )
        self.container = build_container(settings)
        view = self.container.start_session.execute(StartSessionCommand(title="Gestos"))
        self.session_id = SessionId(view.session_id)
        self.container.load_deck.execute(
            LoadDeckCommand(session_id=self.session_id, deck_id="deck", slide_count=1)
        )
        self.container.descriptions.save(
            SlideDescription(
                slide=SlideIdentifier(DeckId("deck"), 0),
                content=_HTML,
                fmt=DescriptionFormat.HTML,
            )
        )

    def tearDown(self) -> None:
        self.container.shutdown()

    async def _point_and_speak(self, body: dict) -> str:
        response = await update_pointer(
            self.session_id.value, _JsonRequest(body), self.container
        )
        self.assertTrue(response["ok"])
        result = self.container.process_fragment.execute(
            TranscriptFragmentCommand(
                session_id=self.session_id, text="Aqui vemos la frecuencia de enero"
            )
        )
        clarification = self.container.clarifications.get(
            ClarificationId(result.clarification_id)
        )
        return clarification.pointed_element

    async def test_gesture_pointer_reaches_prompt_as_approximate(self) -> None:
        pointed = await self._point_and_speak({"x": 0.5, "y": 0.6, "source": "gesture"})

        self.assertIn("la tabla", pointed)
        self.assertIn("[posición aproximada]", pointed)

    async def test_mouse_pointer_on_exact_box_is_precise(self) -> None:
        pointed = await self._point_and_speak({"x": 0.5, "y": 0.6})

        self.assertIn("la tabla", pointed)
        self.assertNotIn("[posición aproximada]", pointed)

    async def test_invalid_source_returns_400(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            await update_pointer(
                self.session_id.value,
                _JsonRequest({"x": 0.5, "y": 0.5, "source": "laser"}),
                self.container,
            )
        self.assertEqual(raised.exception.status_code, 400)

    async def test_non_object_body_returns_400(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            await update_pointer(self.session_id.value, _JsonRequest([0.5, 0.5]), self.container)
        self.assertEqual(raised.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
