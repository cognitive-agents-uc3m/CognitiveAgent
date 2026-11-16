"""Valoraciones "No entendi" de los alumnos sobre las aclaraciones.

El alumno (student_local.py) y el profesor (gui.py) son procesos distintos que solo
comparten el disco, asi que cada valoracion se anade como una linea a
<data_dir>/feedback/<session_id>.jsonl. Sin directorio se guarda en memoria (tests).
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class FeedbackRecord:
    at: float
    session_id: str
    clarification_id: str
    clarification_text: str
    slide_number: int | None
    reporter: str


class ClarificationFeedbackStore:
    def __init__(self, directory: Path | None = None, *, ignore_repeat_seconds: float = 3.0, clock=time.time):
        self._dir = Path(directory) if directory else None
        self._memory: dict[str, list[FeedbackRecord]] = {}
        self._lock = threading.Lock()
        self._ignore_repeat = ignore_repeat_seconds
        self._clock = clock

    def _path(self, session_id: str) -> Path:
        assert self._dir is not None
        limpio = "".join(c for c in session_id if c.isalnum() or c in "-_") or "sin-sesion"
        return self._dir / f"{limpio}.jsonl"

    def records(self, session_id: str) -> list[FeedbackRecord]:
        if self._dir is None:
            return list(self._memory.get(session_id, []))
        path = self._path(session_id)
        if not path.exists():
            return []
        salida = []
        for linea in path.read_text(encoding="utf-8").splitlines():
            try:
                salida.append(FeedbackRecord(**json.loads(linea)))
            except (ValueError, TypeError):
                continue
        return salida

    def record(self, *, session_id: str, clarification_id: str, clarification_text: str,
               slide_number: int | None, reporter: str) -> bool:
        """Guarda la valoracion. Devuelve False si es una pulsacion repetida al instante."""
        ahora = self._clock()
        with self._lock:
            for previo in reversed(self.records(session_id)):
                if ahora - previo.at > self._ignore_repeat:
                    break
                if previo.reporter == reporter and previo.clarification_id == clarification_id:
                    return False
            registro = FeedbackRecord(ahora, session_id, clarification_id, clarification_text,
                                      slide_number, reporter)
            if self._dir is None:
                self._memory.setdefault(session_id, []).append(registro)
            else:
                self._dir.mkdir(parents=True, exist_ok=True)
                with self._path(session_id).open("a", encoding="utf-8") as f:
                    f.write(json.dumps(asdict(registro), ensure_ascii=False) + "\n")
            return True

    def report(self, session_id: str) -> list[dict]:
        """Una entrada por aclaracion marcada, en el orden en que se marco por primera vez."""
        grupos: dict[str, dict] = {}
        for r in self.records(session_id):
            g = grupos.setdefault(r.clarification_id, {
                "clarification_id": r.clarification_id,
                "clarification_text": r.clarification_text,
                "slide_number": r.slide_number,
                "count": 0,
                "first_at": r.at,
                "_reporters": set(),
            })
            g["count"] += 1
            g["_reporters"].add(r.reporter)
        salida = []
        for g in grupos.values():
            g["students"] = len(g.pop("_reporters"))
            salida.append(g)
        return salida

    def summary(self, session_id: str, *, window_seconds: float, threshold: int) -> dict:
        ahora = self._clock()
        todos = self.records(session_id)
        recientes = [r for r in todos if ahora - r.at <= window_seconds]
        ultimo = recientes[-1] if recientes else None
        return {
            "total": len(todos),
            "recent": len(recientes),
            "window_seconds": window_seconds,
            "threshold": threshold,
            "alert": len(recientes) >= threshold,
            "last_at": ultimo.at if ultimo else None,
            "last_clarification_id": ultimo.clarification_id if ultimo else None,
            "last_clarification_text": ultimo.clarification_text if ultimo else "",
            "last_slide_number": ultimo.slide_number if ultimo else None,
        }
