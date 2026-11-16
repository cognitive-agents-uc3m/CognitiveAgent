from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi import UploadFile

from cognitive_agent.adapters.inbound.http.teacher_router import preview_audio
from cognitive_agent.application.dto import TranscriptionResult
from cognitive_agent.domain.value_objects.subject import Subject


class _PreviewSpeechToText:
    def __init__(self) -> None:
        self.calls = []

    def transcribe(self, audio, *, context_hint=""):
        self.calls.append((audio.data, context_hint))
        return TranscriptionResult(
            text="Aqui podeis ver la tabla",
            provider="fake",
            model="fake-preview",
        )


class _Sessions:
    def get(self, _session_id):
        return SimpleNamespace(subject=Subject.GENERIC)


class AudioPreviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_preview_detects_deixis_without_processing_a_final_fragment(self) -> None:
        stt = _PreviewSpeechToText()
        container = SimpleNamespace(
            stt=stt,
            sessions=_Sessions(),
        )
        upload = UploadFile(filename="preview.wav", file=io.BytesIO(b"RIFFaudio"))

        payload = await preview_audio("session-1", upload, container)

        self.assertEqual(payload["text"], "Aqui podeis ver la tabla")
        self.assertTrue(payload["detected"])
        self.assertEqual(payload["expression"], "Aqui")
        self.assertEqual(stt.calls, [(b"RIFFaudio", "")])

    async def test_preview_ignores_whisper_hallucination(self) -> None:
        stt = _PreviewSpeechToText()
        stt.transcribe = lambda audio, context_hint="": TranscriptionResult(
            text="Subtítulos realizados por la comunidad de Amara.org",
            provider="fake", model="fake-preview",
        )
        container = SimpleNamespace(stt=stt, sessions=_Sessions())
        upload = UploadFile(filename="preview.wav", file=io.BytesIO(b"RIFFaudio"))

        payload = await preview_audio("session-1", upload, container)

        self.assertEqual(payload, {"text": "", "detected": False, "expression": ""})


if __name__ == "__main__":
    unittest.main()
