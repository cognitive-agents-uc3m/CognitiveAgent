from __future__ import annotations
import logging
import threading
from collections import deque
from typing import Callable, Iterable
from ...domain.events import DomainEvent
from ...domain.value_objects.identifiers import SessionId
logger = logging.getLogger(__name__)
EventHandler = Callable[[DomainEvent], None]
class InProcessEventBus:
    def __init__(self, *, history_size: int = 200, conversation_dir=None) -> None:
        self._handlers: list[tuple[EventHandler, tuple[type, ...] | None]] = []
        self._lock = threading.RLock()
        self._history: dict[str, deque[DomainEvent]] = {}
        self._history_totals: dict[str, int] = {}
        self._history_size = history_size
        self._private: set[str] = set()
        self._conversation_db = None
        if conversation_dir is not None:
            import sqlite3
            from pathlib import Path
            directory = Path(conversation_dir)
            directory.mkdir(parents=True, exist_ok=True)
            self._conversation_db = directory / 'conversations.sqlite3'
            with sqlite3.connect(self._conversation_db) as db:
                db.execute('CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, session TEXT NOT NULL, payload TEXT NOT NULL)')
                db.execute('CREATE INDEX IF NOT EXISTS messages_session ON messages(session,id)')
    # Aclaraciones privadas del alumno (sus preguntas escritas): sus eventos siguen llegando
    # a los suscriptores (evidencias de /revision), pero no al historial que lee la pagina
    # del profesor ni a la conversacion profesor-IA guardada.
    def mark_private(self, clarification_id: str) -> None:
        with self._lock:
            self._private.add(str(clarification_id))
    def is_private(self, event: DomainEvent) -> bool:
        cid = getattr(event, "clarification_id", None)
        if cid is None:
            return False
        return str(getattr(cid, "value", cid)) in self._private
    def publish(self, event: DomainEvent) -> None:
        privado = self.is_private(event)
        with self._lock:
            handlers = list(self._handlers)
            key = event.session_id.value
            if not privado:
                bucket = self._history.setdefault(key, deque(maxlen=self._history_size))
                bucket.append(event)
                self._history_totals[key] = self._history_totals.get(key, 0) + 1
            if self._conversation_db and event.name in CONVERSATION_EVENTS and not privado:
                import json
                import sqlite3
                with sqlite3.connect(self._conversation_db) as db:
                    db.execute('INSERT INTO messages(session,payload) VALUES (?,?)',
                               (key,json.dumps(event_to_dict(event),ensure_ascii=False)))
        for handler, event_types in handlers:
            if event_types is not None and not isinstance(event, event_types):
                continue
            try:
                handler(event)
            except Exception:
                logger.exception("Fallo un suscriptor del evento %s", event.name)
    def subscribe(
        self, handler: EventHandler, *, event_types: tuple[type, ...] | None = None
    ) -> Callable[[], None]:
        entry = (handler, event_types)
        with self._lock:
            self._handlers.append(entry)
        def unsubscribe() -> None:
            with self._lock:
                if entry in self._handlers:
                    self._handlers.remove(entry)
        return unsubscribe
    def history(self, session_id: SessionId, *, since: int = 0) -> list[DomainEvent]:
        with self._lock:
            bucket = self._history.get(session_id.value)
            events = list(bucket) if bucket else []
        return events[since:]
    def clear(self, session_id: SessionId | None = None) -> None:
        with self._lock:
            if session_id is None:
                self._history.clear()
                self._history_totals.clear()
            else:
                self._history.pop(session_id.value, None)
                self._history_totals.pop(session_id.value, None)
    def history_page(self, session_id: SessionId, *, since: int = 0) -> tuple[list[DomainEvent], int]:
        with self._lock:
            key = session_id.value
            events = list(self._history.get(key, ()))
            total = self._history_totals.get(key, 0)
            first = total - len(events)
            cursor = first if since > total else max(first, since, 0)
            return events[cursor-first:], total
    def handler_count(self) -> int:
        with self._lock:
            return len(self._handlers)
    def conversation(self, session_id: SessionId) -> list[dict]:
        if self._conversation_db:
            import json
            import sqlite3
            with sqlite3.connect(self._conversation_db) as db:
                return [json.loads(row[0]) for row in db.execute(
                    'SELECT payload FROM messages WHERE session=? ORDER BY id',(session_id.value,))]
        return [event_to_dict(e) for e in self.history(session_id)
                if e.name in CONVERSATION_EVENTS and not self.is_private(e)]
CONVERSATION_EVENTS = {'TranscriptFragmentReceived','ClarificationReady',
                       'DeicticExpressionDismissed','ClarificationFailed'}
class RecordingEventBus(InProcessEventBus):
    def __init__(self) -> None:
        super().__init__(history_size=10_000)
        self.recorded: list[DomainEvent] = []
    def publish(self, event: DomainEvent) -> None:
        self.recorded.append(event)
        super().publish(event)
    def of_type(self, *types: type) -> list[DomainEvent]:
        return [e for e in self.recorded if isinstance(e, types)]
    def names(self) -> list[str]:
        return [e.name for e in self.recorded]
    def reset(self) -> None:
        self.recorded.clear()
        self.clear()
def event_to_dict(event: DomainEvent) -> dict:
    from dataclasses import fields
    payload: dict = {"event": event.name}
    for f in fields(event):
        value = getattr(event, f.name)
        payload[f.name] = _serialize(value)
    return payload
def _serialize(value: object):
    from dataclasses import asdict, is_dataclass
    from datetime import datetime
    from enum import Enum
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, SessionId):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        try:
            return {k: _serialize(v) for k, v in asdict(value).items()}
        except Exception:
            return str(value)
    if isinstance(value, Iterable):
        return [_serialize(v) for v in value]
    return str(value)
