from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.outbound.speech_to_text.fake import FakeSpeechToText
from cognitive_agent.application.dto import AudioChunk, TranscriptFragmentCommand
from cognitive_agent.application.use_cases.transcript import ProcessTranscriptFragment
from cognitive_agent.domain.value_objects.identifiers import SessionId


class _Sessions:
    def __init__(self) -> None:
        self.session = SimpleNamespace(
            context=SimpleNamespace(as_text=lambda: "aqui vemos una deixis ya resuelta")
        )

    def get(self, _session_id):
        return self.session


class _Clock:
    def __init__(self) -> None:
        self.value = 0.0

    def monotonic(self) -> float:
        self.value += 0.01
        return self.value


class _Telemetry:
    def record_latency(self, *_args, **_kwargs) -> None:
        pass


class SttContextIsolationTests(unittest.TestCase):
    def test_previous_transcriptions_are_not_sent_back_to_stt(self) -> None:
        stt = FakeSpeechToText(text="frase nueva")
        use_case = ProcessTranscriptFragment(
            sessions=_Sessions(),
            clarifications=None,
            detector=None,
            stt=stt,
            clock=_Clock(),
            events=None,
            scheduler=None,
            telemetry=_Telemetry(),
            prompts=None,
            settings=None,
        )
        command = TranscriptFragmentCommand(
            session_id=SessionId("session-1"),
            audio=AudioChunk(data=b"audio"),
        )

        text = use_case._resolve_text(command)

        self.assertEqual(text, "frase nueva")
        self.assertEqual(stt.calls, [(5, "")])

    def test_whisper_hallucinations_are_not_processed(self) -> None:
        for phrase in (
            "¡Suscríbete!",
            "SUBTÍTULOS REALIZADOS POR LA COMUNIDAD DE AMARA.ORG",
            "Subtítulos por la comunidad de Amara.org.",
            "¡Suscríbete! ¡Suscríbete!",
        ):
            with self.subTest(phrase=phrase):
                use_case = ProcessTranscriptFragment(
                    sessions=_Sessions(),
                    clarifications=None,
                    detector=None,
                    stt=FakeSpeechToText(text=phrase),
                    clock=_Clock(),
                    events=None,
                    scheduler=None,
                    telemetry=_Telemetry(),
                    prompts=None,
                    settings=None,
                )
                result = use_case.execute(TranscriptFragmentCommand(
                    session_id=SessionId("session-1"),
                    audio=AudioChunk(data=b"audio"),
                ))
                self.assertFalse(result.accepted)
                self.assertEqual(result.text, "")

    def test_real_speech_containing_keyword_is_preserved(self) -> None:
        stt = FakeSpeechToText(text="Aquí pone suscríbete en la diapositiva")
        use_case = ProcessTranscriptFragment(
            sessions=_Sessions(), clarifications=None, detector=None, stt=stt,
            clock=_Clock(), events=None, scheduler=None, telemetry=_Telemetry(),
            prompts=None, settings=None,
        )
        text = use_case._resolve_text(TranscriptFragmentCommand(
            session_id=SessionId("session-1"), audio=AudioChunk(data=b"audio"),
        ))
        self.assertEqual(text, "Aquí pone suscríbete en la diapositiva")


if __name__ == "__main__":
    unittest.main()
