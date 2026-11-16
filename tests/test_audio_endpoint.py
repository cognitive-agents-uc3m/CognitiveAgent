from __future__ import annotations

import asyncio
import io
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi import UploadFile

from cognitive_agent.adapters.inbound.http.teacher_router import submit_audio
from cognitive_agent.application.dto import ProcessFragmentResult


class _BlockingProcessFragment:
    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()
        self.command = None

    def execute(self, command):
        self.command = command
        self.started.set()
        self.release.wait(timeout=1.0)
        return ProcessFragmentResult(accepted=True, text="Esto", detected=False)


class _Container:
    def __init__(self) -> None:
        self.process_fragment = _BlockingProcessFragment()


class AudioEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_blocking_transcription_does_not_block_event_loop(self) -> None:
        container = _Container()
        upload = UploadFile(filename="segmento.wav", file=io.BytesIO(b"RIFFaudio"))

        task = asyncio.create_task(submit_audio("session-1", upload, container))
        started = await asyncio.to_thread(container.process_fragment.started.wait, 0.5)
        self.assertTrue(started)

        # Este yield debe completarse aunque la transcripcion siga bloqueada.
        await asyncio.sleep(0.01)
        self.assertFalse(task.done())

        container.process_fragment.release.set()
        payload = await asyncio.wait_for(task, timeout=0.5)

        self.assertEqual(payload["text"], "Esto")
        self.assertEqual(container.process_fragment.command.audio.data, b"RIFFaudio")


if __name__ == "__main__":
    unittest.main()
