from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.inbound.gradio.student_app import StudentUiAdapter
from cognitive_agent.adapters.outbound.feedback import ClarificationFeedbackStore
from cognitive_agent.domain.value_objects.identifiers import SessionId


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def _report(store, reporter="a", clarification="c1"):
    return store.record(session_id="s1", clarification_id=clarification,
                        clarification_text="Se refiere al atributo nombre.",
                        slide_number=2, reporter=reporter)


class FeedbackStoreTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ClarificationFeedbackStore(Path(self.tmp.name), ignore_repeat_seconds=3, clock=self.clock)

    def tearDown(self):
        self.tmp.cleanup()

    def test_double_press_from_same_student_counts_once(self):
        self.assertTrue(_report(self.store))
        self.clock.now += 1
        self.assertFalse(_report(self.store))
        self.clock.now += 5
        self.assertTrue(_report(self.store))
        self.assertEqual(len(self.store.records("s1")), 2)

    def test_other_student_is_not_deduplicated(self):
        self.assertTrue(_report(self.store, reporter="a"))
        self.assertTrue(_report(self.store, reporter="b"))

    def test_alert_after_threshold_inside_window(self):
        for _ in range(2):
            _report(self.store); self.clock.now += 10
        self.assertFalse(self.store.summary("s1", window_seconds=120, threshold=3)["alert"])
        _report(self.store)
        resumen = self.store.summary("s1", window_seconds=120, threshold=3)
        self.assertTrue(resumen["alert"])
        self.assertEqual(resumen["recent"], 3)
        self.assertEqual(resumen["last_clarification_text"], "Se refiere al atributo nombre.")
        self.clock.now += 200
        self.assertFalse(self.store.summary("s1", window_seconds=120, threshold=3)["alert"])

    def test_another_process_reads_the_same_records(self):
        _report(self.store)
        otro = ClarificationFeedbackStore(Path(self.tmp.name), clock=self.clock)
        self.assertEqual(otro.summary("s1", window_seconds=120, threshold=1)["total"], 1)


class FeedbackReportTests(unittest.TestCase):
    def test_groups_by_clarification_in_first_press_order(self):
        clock = Clock()
        store = ClarificationFeedbackStore(None, clock=clock)
        _report(store, reporter="a", clarification="c2"); clock.now += 10
        _report(store, reporter="a", clarification="c1"); clock.now += 10
        _report(store, reporter="b", clarification="c2"); clock.now += 10
        _report(store, reporter="b", clarification="c2")
        informe = store.report("s1")
        self.assertEqual([i["clarification_id"] for i in informe], ["c2", "c1"])
        self.assertEqual((informe[0]["count"], informe[0]["students"]), (3, 2))
        self.assertEqual(informe[0]["slide_number"], 2)


class StudentButtonTests(unittest.TestCase):
    def _ui(self, vista):
        store = ClarificationFeedbackStore(None)
        container = SimpleNamespace(
            feedback=store,
            get_latest_clarification=SimpleNamespace(execute=lambda sid: vista),
        )
        return StudentUiAdapter(container, SessionId("s1")), store

    def test_reports_latest_clarification(self):
        vista = SimpleNamespace(is_available=True, clarification_id="c9", text="Es la clase Usuario.", slide_number=1)
        ui, store = self._ui(vista)
        self.assertIn("registrado", ui.report_clarification("alumno-1"))
        self.assertIn("Ya habías avisado", ui.report_clarification("alumno-1"))
        self.assertEqual([r.clarification_id for r in store.records("s1")], ["c9"])

    def test_without_clarification_nothing_is_recorded(self):
        ui, store = self._ui(None)
        self.assertIn("No hay ninguna", ui.report_clarification("alumno-1"))
        self.assertEqual(store.records("s1"), [])


if __name__ == "__main__":
    unittest.main()
