from __future__ import annotations

import sys
import unittest
import io
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.inbound.http.app import _schedule_stt_warm_up
from cognitive_agent.adapters.outbound.speech_to_text.whisper_local import WhisperSpeechToText


class _RecordingScheduler:
    def __init__(self) -> None:
        self.submitted = []

    def submit(self, callback):
        self.submitted.append(callback)


class _WarmableStt:
    def warm_up(self) -> bool:
        return True


class _FakeWhisperModel:
    def __init__(self) -> None:
        self.calls = []
        self.consumed = 0

    def transcribe(self, samples, **kwargs):
        self.calls.append((samples, kwargs))
        def segments():
            self.consumed += 1
            yield SimpleNamespace(text=" Hola")
            yield SimpleNamespace(text=" mundo")
        return segments(), SimpleNamespace()


def _wav_bytes() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(np.zeros(16000, dtype=np.int16).tobytes())
    return output.getvalue()


class SttWarmUpTests(unittest.TestCase):
    def test_whisper_does_not_reuse_previous_text_by_default(self) -> None:
        stt = WhisperSpeechToText(model_size="tiny", device="cpu")

        self.assertFalse(stt._condition_on_previous_text)

    def test_startup_schedules_warmup_without_waiting_for_it(self) -> None:
        scheduler = _RecordingScheduler()
        container = SimpleNamespace(stt=_WarmableStt(), scheduler=scheduler)

        scheduled = _schedule_stt_warm_up(container)

        self.assertTrue(scheduled)
        self.assertEqual(len(scheduler.submitted), 1)

    def test_whisper_warmup_loads_and_runs_model_only_once(self) -> None:
        model = _FakeWhisperModel()
        model_args = []
        whisper_module = SimpleNamespace(WhisperModel=lambda *args, **kwargs: (
            model_args.append((args, kwargs)) or model
        ))
        stt = WhisperSpeechToText(model_size="tiny", device="cpu")

        with patch.dict(sys.modules, {"faster_whisper": whisper_module}):
            self.assertTrue(stt.warm_up())
            self.assertTrue(stt.warm_up())

        self.assertEqual(model_args, [(("tiny",), {"device": "cpu", "compute_type": "int8"})])
        self.assertEqual(len(model.calls), 1)
        self.assertEqual(model.consumed, 1)
        samples, options = model.calls[0]
        self.assertEqual(samples.shape, (16000,))
        self.assertFalse(options["condition_on_previous_text"])
        self.assertFalse(options["vad_filter"])

    def test_transcription_consumes_segments_before_returning(self) -> None:
        from cognitive_agent.application.dto import AudioChunk

        model = _FakeWhisperModel()
        stt = WhisperSpeechToText(model_size="small", device="cpu")
        stt._model = model

        result = stt.transcribe(AudioChunk(data=_wav_bytes(), mime_type="audio/wav"))

        self.assertEqual(result.text, "Hola mundo")
        self.assertEqual(result.model, "small")
        self.assertEqual(model.consumed, 1)
        self.assertEqual(model.calls[0][1]["language"], "es")
        self.assertEqual(model.calls[0][1]["beam_size"], 5)
        self.assertIsNone(model.calls[0][1]["initial_prompt"])

    def test_auto_device_uses_cuda_when_available(self) -> None:
        model_args = []
        whisper_module = SimpleNamespace(WhisperModel=lambda *args, **kwargs: (
            model_args.append((args, kwargs)) or _FakeWhisperModel()
        ))
        ct2_module = SimpleNamespace(get_cuda_device_count=lambda: 1)
        stt = WhisperSpeechToText(model_size="small", device="auto")

        with patch.dict(sys.modules, {
            "faster_whisper": whisper_module, "ctranslate2": ct2_module,
        }):
            stt._get_model()

        self.assertEqual(model_args, [(("small",), {
            "device": "cuda", "compute_type": "float16",
        })])


if __name__ == "__main__":
    unittest.main()
