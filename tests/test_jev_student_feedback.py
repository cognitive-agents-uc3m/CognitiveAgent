from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.inbound.gradio.student_app import StudentUiAdapter, build_student_app
from cognitive_agent.adapters.inbound.http.schemas import clarification_payload
from cognitive_agent.adapters.outbound.events import event_to_dict
from cognitive_agent.adapters.outbound.persistence.file_store import FileSessionRepository
from cognitive_agent.adapters.outbound.persistence.in_memory import InMemoryClarificationRepository
from cognitive_agent.adapters.outbound.persistence.serialization import session_from_dict, session_to_dict
from cognitive_agent.application.dto import TranscriptFragmentCommand
from cognitive_agent.application.settings import ApplicationSettings
from cognitive_agent.application.use_cases.clarification import GetLatestClarification
from cognitive_agent.application.use_cases.transcript import ProcessTranscriptFragment
from cognitive_agent.domain.entities.classroom_session import ClassroomSession
from cognitive_agent.domain.entities.slide import Deck
from cognitive_agent.domain.value_objects.deictic import DeicticDetection, DeicticExpression, DeicticKind
from cognitive_agent.domain.value_objects.identifiers import ClarificationId, DeckId, SessionId
from cognitive_agent.domain.value_objects.subject import Subject


class JevStudentFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.now = datetime(2026, 10, 6, 12, tzinfo=timezone.utc)
        self.session_id = SessionId("feedback-session")
        self.sessions = FileSessionRepository(self.temp.name)
        session = ClassroomSession(self.session_id, Subject.GENERIC, self.now)
        session.load_deck(Deck(DeckId("deck"), 2))
        self.sessions.create(session)
        # El alumno usa otro repositorio, como en los dos contenedores Docker.
        self.student_sessions = FileSessionRepository(self.temp.name)
        self.clarifications = InMemoryClarificationRepository()
        self.detector = Mock()
        self.process = ProcessTranscriptFragment(
            sessions=self.sessions, clarifications=self.clarifications,
            detector=self.detector, stt=None,
            clock=Mock(now=Mock(return_value=self.now), monotonic=Mock(return_value=0.0)),
            events=Mock(), scheduler=Mock(), telemetry=Mock(),
            prompts=Mock(ref=Mock(return_value=None)), settings=ApplicationSettings(),
        )
        self.container = SimpleNamespace(
            sessions=self.student_sessions,
            get_latest_clarification=GetLatestClarification(self.student_sessions, self.clarifications),
            settings=ApplicationSettings(),
        )
        self.ui = StudentUiAdapter(self.container, self.session_id)

    def process_decision(self, detection, at=None):
        self.detector.detect.return_value = detection
        return self.process.execute(TranscriptFragmentCommand(
            self.session_id, text="Aquí vemos la tabla", received_at=at or self.now,
        ))

    def negative(self, probability=0.12):
        return DeicticDetection.none(
            "no necesita aclaracion", detector="rules_then_jev",
            decision_probability=probability, decision_threshold=0.5,
        )

    def positive(self):
        return DeicticDetection(
            expressions=(DeicticExpression("Aquí", DeicticKind.PLACE, 0, 4),),
            detector="rules_then_jev", decision_probability=0.873, decision_threshold=0.5,
        )

    def test_negative_decision_is_stored_without_creating_clarification(self):
        result = self.process_decision(self.negative())
        self.assertFalse(result.detected)
        self.assertFalse(result.clarification_id)
        self.assertEqual(self.student_sessions.get(self.session_id).latest_jev_probability, 0.12)
        self.assertEqual(self.ui.clarification_state(), ("", ""))
        event = self.process.events.publish.call_args.args[0]
        self.assertEqual(event_to_dict(event)["jev_probability"], 0.12)

    def test_no_message_without_jev_evaluation(self):
        self.process_decision(DeicticDetection.none(detector="rules"))
        self.assertEqual(self.ui.clarification_state(), ("", ""))
        self.assertIsNone(self.student_sessions.get(self.session_id).latest_jev_probability)
        event = self.process.events.publish.call_args.args[0]
        self.assertIsNone(event_to_dict(event)["jev_probability"])

    def test_fallback_and_other_classifiers_do_not_show_jev_confidence(self):
        for detector in ("rules_then_jev_fallback", "rules_then_nimble"):
            with self.subTest(detector=detector):
                self.process_decision(DeicticDetection.none(detector=detector, decision_probability=0.2))
                self.assertIsNone(self.student_sessions.get(self.session_id).latest_jev_probability)

    def test_ready_clarification_has_its_own_confidence_after_later_negative_decision(self):
        result = self.process_decision(self.positive())
        pending = self.clarifications.get(ClarificationId(result.clarification_id))
        self.clarifications.save(pending.succeed("La frecuencia es 15.", at=self.now))
        self.process_decision(self.negative(), self.now + timedelta(seconds=1))
        self.assertEqual(self.ui.clarification_state(), (
            "La frecuencia es 15.", result.clarification_id,
        ))
        view = self.container.get_latest_clarification.execute(self.session_id)
        self.assertEqual(clarification_payload(view)["jev_probability"], 0.873)
        self.assertEqual(self.student_sessions.get(self.session_id).latest_jev_probability, 0.12)
        self.assertEqual(self.clarifications.latest_for_session(self.session_id).text, "La frecuencia es 15.")

    def test_positive_decision_replaces_stored_negative_decision(self):
        self.process_decision(self.negative())
        self.process_decision(self.positive(), self.now + timedelta(seconds=1))
        self.assertTrue(self.student_sessions.get(self.session_id).latest_jev_needs_clarification)

    def test_late_older_result_does_not_replace_latest_decision(self):
        self.process_decision(self.negative(0.25), self.now + timedelta(seconds=2))
        self.process_decision(self.negative(0.1), self.now)
        self.assertEqual(self.student_sessions.get(self.session_id).latest_jev_probability, 0.25)

    def test_older_session_data_without_jev_fields_is_supported(self):
        data = session_to_dict(self.sessions.get(self.session_id))
        for key in ("latest_jev_probability", "latest_jev_needs_clarification", "latest_jev_decided_at"):
            data.pop(key)
        restored = session_from_dict(data)
        self.assertIsNone(restored.latest_jev_probability)
        self.assertIsNone(restored.latest_jev_needs_clarification)

    def test_gradio_callbacks_return_values_for_all_bound_outputs(self):
        self.container.get_current_slide = Mock(execute=Mock(return_value=SimpleNamespace(label="Diapositiva 1")))
        self.container.notes = Mock(get_or_create=Mock(return_value=Mock(render_raw=Mock(return_value=""))))
        self.container.update_notes = Mock(execute=Mock(return_value=SimpleNamespace(
            restored_markers=(), inserted_markers=(), announcement="",
        )))
        self.process_decision(self.negative())
        app = build_student_app(self.container, self.session_id)
        for fn in app.fns.values():
            if fn.fn is None or fn.fn.__name__ not in ("on_load", "on_tick"):
                continue
            result = fn.fn("", "") if fn.fn.__name__ == "on_tick" else fn.fn()
            self.assertEqual(len(result), len(fn.outputs))
            self.assertNotIn("Confianza JEV", str(result))
            self.assertNotIn("No es necesaria una aclaración", str(result))
        component_ids = {getattr(component, "elem_id", None) for component in app.blocks.values()}
        self.assertNotIn("jev-confidence", component_ids)
        self.assertNotIn("jev-decision", component_ids)


if __name__ == "__main__":
    unittest.main()
