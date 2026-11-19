from __future__ import annotations
import logging
import threading
import re
import time
from difflib import SequenceMatcher
from dataclasses import dataclass, field
from ...domain.entities.clarification import Clarification
from ...domain.errors import SessionAlreadyEnded, SessionNotFound
from ...domain.events import (
    ClarificationRequested,
    DeicticExpressionDetected,
    DeicticExpressionDismissed,
    TranscriptFragmentReceived,
)
from ...domain.value_objects.deictic import DeicticExpression, DeicticKind
from ...domain.value_objects.identifiers import SessionId
from ...domain.value_objects.prompt import PromptRef
from ...domain.value_objects.subject import Subject
from ...domain.value_objects.transcript import (
    TranscriptFragment,
    is_whisper_hallucination,
    normalize_text,
)
from ..dto import ProcessFragmentResult, TranscriptFragmentCommand
from ..ports.outbound import (
    ClarificationRepository,
    ClockPort,
    DeicticDetectionLogPort,
    DeicticDetectorPort,
    EventPublisherPort,
    PromptRepositoryPort,
    SessionRepository,
    SpeechToTextPort,
    TaskSchedulerPort,
    TelemetryEvent,
    TelemetryPort,
)
from ..settings import ApplicationSettings
logger = logging.getLogger(__name__)
# Sustituye a la expresion deictica cuando es el alumno quien pide la aclaracion: los
# prompts de diapositiva y de pizarra la muestran en "Expresion deictica detectada".
STUDENT_REQUEST_EXPRESSION = (
    "ninguna; el alumno ciego ha pulsado «Pedir aclaración» porque no sabe a qué contenido "
    "visual se refiere el profesor. Aclara el elemento del que habla la última frase del "
    "profesor y, si hay un punto señalado, empieza por ese elemento"
)
STUDENT_REQUEST_DETECTOR = "alumno"
STUDENT_QUESTION_DETECTOR = "pregunta"
STUDENT_QUESTION_MAX_CHARS = 300
class ClarificationDebouncer:
    def __init__(self, *, min_interval_seconds: float) -> None:
        self._min_interval = max(0.0, min_interval_seconds)
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
    def should_generate(self, session_id: SessionId, *, monotonic_now: float) -> bool:
        if self._min_interval <= 0:
            return True
        key = session_id.value
        with self._lock:
            previous = self._last.get(key)
            if previous is not None and (monotonic_now - previous) < self._min_interval:
                return False
            self._last[key] = monotonic_now
            return True
    def forget(self, session_id: SessionId) -> None:
        with self._lock:
            self._last.pop(session_id.value, None)
@dataclass(slots=True)
class DetectDeicticExpression:
    detector: DeicticDetectorPort
    clock: ClockPort
    telemetry: TelemetryPort
    def execute(
        self,
        text: str,
        *,
        subject: Subject = Subject.GENERIC,
        context: str = "",
    ):
        started = self.clock.monotonic()
        detection = self.detector.detect(
            normalize_text(text), subject=subject, context=context
        )
        elapsed_ms = (self.clock.monotonic() - started) * 1000.0
        self.telemetry.record_latency(
            "deixis.detection",
            elapsed_ms,
            detector=detection.detector,
            detected=detection.detected,
            probability=detection.decision_probability,
            threshold=detection.decision_threshold,
        )
        return detection
@dataclass(slots=True)
class ProcessTranscriptFragment:
    sessions: SessionRepository
    clarifications: ClarificationRepository
    detector: DeicticDetectorPort
    stt: SpeechToTextPort | None
    clock: ClockPort
    events: EventPublisherPort
    scheduler: TaskSchedulerPort
    telemetry: TelemetryPort
    prompts: PromptRepositoryPort
    settings: ApplicationSettings
    deictic_log: DeicticDetectionLogPort | None = None
    pointer_resolver: object = None
    generate_callback: object = None
    _recent_audio: dict = field(default_factory=dict,init=False,repr=False)
    _audio_lock: object = field(default_factory=threading.Lock,init=False,repr=False)
    _student_requests: dict = field(default_factory=dict,init=False,repr=False)
    _student_questions: dict = field(default_factory=dict,init=False,repr=False)
    def _duplicate_audio(self, command, text):
        if command.audio is None or normalize_text(command.text):return False
        normalized=' '.join(re.findall(r'\w+',text.casefold()))
        now=time.monotonic()
        with self._audio_lock:
            self._recent_audio={sid:[(at,t) for at,t in entries if now-at<2]
                                for sid,entries in self._recent_audio.items()
                                if entries and now-entries[-1][0]<2}
            entries=self._recent_audio.setdefault(command.session_id.value,[])
            for at,previous in entries:
                same=normalized==previous
                similar=min(len(normalized.split()),len(previous.split()))>=5 and SequenceMatcher(None,normalized,previous).ratio()>=.9
                if same or similar:return True
            entries.append((now,normalized))
        return False
    debouncer: ClarificationDebouncer = field(
        default_factory=lambda: ClarificationDebouncer(min_interval_seconds=3.0)
    )
    def execute(self, command: TranscriptFragmentCommand) -> ProcessFragmentResult:
        if not command.has_payload:
            return ProcessFragmentResult(accepted=False, reason="fragmento vacio")
        text = self._resolve_text(command)
        if not text:
            return ProcessFragmentResult(accepted=False, reason="sin voz legible")
        if self._duplicate_audio(command,text):
            return ProcessFragmentResult(accepted=False,reason='segmento de audio duplicado')
        now = command.received_at or self.clock.now()
        with self.sessions.transaction(command.session_id) as session:
            fragment = session.observe_fragment(
                TranscriptFragment(
                    text=text, received_at=now, session_id=command.session_id
                )
            )
            subject = session.subject
            slide_count = session.slide_count
            recent_context = session.context.preceding_text(
                slide=fragment.slide,
                now=now,
                max_age_seconds=self.settings.session.context_max_age_seconds,
                max_fragments=self.settings.session.context_max_previous_fragments,
                max_chars=self.settings.session.context_max_chars,
            )
            puntero = session.fresh_pointer(now=now)
            document_path = session.deck.source_name if session.deck else ""
        self.events.publish(
            TranscriptFragmentReceived(
                occurred_at=now,
                session_id=command.session_id,
                text=text,
                slide=fragment.slide,
            )
        )
        detection_started = self.clock.monotonic()
        detection = self.detector.detect(
            text, subject=subject, context=recent_context
        )
        self.telemetry.record_latency(
            "deixis.detection",
            (self.clock.monotonic() - detection_started) * 1000.0,
            detector=detection.detector,
            detected=detection.detected,
            session_id=command.session_id.value,
            probability=detection.decision_probability,
            threshold=detection.decision_threshold,
        )
        if detection.detector == "rules_then_jev" and detection.decision_probability is not None:
            with self.sessions.transaction(command.session_id) as session:
                if session.latest_jev_decided_at is None or now >= session.latest_jev_decided_at:
                    session.latest_jev_probability = detection.decision_probability
                    session.latest_jev_needs_clarification = detection.detected
                    session.latest_jev_decided_at = now
                    session.version += 1
        if not detection.detected:
            self.events.publish(
                DeicticExpressionDismissed(
                    occurred_at=now,
                    session_id=command.session_id,
                    text=text,
                    reason=detection.suppressed_by or "sin expresiones deicticas",
                    jev_probability=(
                        detection.decision_probability
                        if detection.detector == "rules_then_jev" else None
                    ),
                )
            )
            return ProcessFragmentResult(
                accepted=True,
                text=text,
                detected=False,
                reason=detection.suppressed_by or "",
                slide_number=fragment.slide.number if fragment.slide else None,
            )
        expression = detection.primary
        self.events.publish(
            DeicticExpressionDetected(
                occurred_at=now,
                session_id=command.session_id,
                expression=expression,
                slide=fragment.slide,
                detector=detection.detector,
            )
        )
        if self.deictic_log is not None and expression is not None:
            self.deictic_log.record_detection(
                session_id=command.session_id,
                occurred_at=now,
                slide_number=fragment.slide.number if fragment.slide else None,
                expression_surface=expression.surface,
                expression_kind=expression.kind.value,
            )
        self.telemetry.record(
            TelemetryEvent(
                name="deixis.detected",
                value=1.0,
                attributes={
                    "session_id": command.session_id.value,
                    "kind": expression.kind.value if expression else "",
                    "confidence": round(detection.max_confidence, 3),
                    "slide_number": fragment.slide.number if fragment.slide else None,
                },
                occurred_at=now,
            )
        )
        if fragment.slide is None or slide_count == 0:
            return ProcessFragmentResult(
                accepted=True,
                text=text,
                detected=True,
                expression=expression.surface if expression else "",
                reason="no hay presentacion activa a la que referirse",
            )
        if not self.debouncer.should_generate(
            command.session_id, monotonic_now=self.clock.monotonic()
        ):
            return ProcessFragmentResult(
                accepted=True,
                text=text,
                detected=True,
                expression=expression.surface if expression else "",
                reason="agrupada con la aclaracion anterior",
                slide_number=fragment.slide.number,
            )
        pointed_element = self._resolve_pointer(puntero, document_path)
        clarification = Clarification.requested(
            session_id=command.session_id,
            slide=fragment.slide,
            trigger_fragment=text,
            description_used="",
            recent_context=recent_context,
            pointed_element=pointed_element,
            trigger_expression=expression,
            jev_probability=(
                detection.decision_probability
                if detection.detector == "rules_then_jev"
                else None
            ),
            classifier_backend=(
                detection.detector.removeprefix("rules_then_")
                if detection.detector in {"rules_then_jev", "rules_then_nimble"}
                else ""
            ),
            classifier_probability=(
                detection.decision_probability
                if detection.detector in {"rules_then_jev", "rules_then_nimble"}
                else None
            ),
            at=now,
            prompt_ref=PromptRef('aclaracion_pizarra','v1',subject),
        )
        self.clarifications.save(clarification)
        self.events.publish(
            ClarificationRequested(
                occurred_at=now,
                session_id=command.session_id,
                clarification_id=clarification.clarification_id,
                slide=fragment.slide,
                pointed_element=pointed_element,
            )
        )
        if self.generate_callback is not None:
            self.scheduler.submit(
                self.generate_callback.execute,
                clarification.clarification_id,
            )
        return ProcessFragmentResult(
            accepted=True,
            text=text,
            detected=True,
            expression=expression.surface if expression else "",
            clarification_id=clarification.clarification_id.value,
            slide_number=fragment.slide.number,
        )
    def request_by_student(
        self, session_id: SessionId, *, min_interval_seconds: float = 5.0
    ) -> ProcessFragmentResult:
        """El alumno pide una aclaracion: sin deteccion, con la diapositiva o la pizarra
        actual, lo ultimo que ha dicho el profesor y el punto senalado si lo hay."""
        now = self.clock.now()
        with self._audio_lock:
            previa = self._student_requests.get(session_id.value)
            ahora_mono = self.clock.monotonic()
            if previa is not None and ahora_mono - previa < min_interval_seconds:
                return ProcessFragmentResult(accepted=False, reason="peticion repetida")
            self._student_requests[session_id.value] = ahora_mono
        with self.sessions.transaction(session_id) as session:
            if not session.is_active:
                raise SessionAlreadyEnded("La clase ha terminado.")
            slide = session.current_slide
            if slide is None:
                return ProcessFragmentResult(
                    accepted=False, reason="no hay diapositiva ni pizarra activa")
            ultima = session.context.latest
            frase = ultima.normalized if ultima else ""
            recent_context = session.context.preceding_text(
                slide=slide,
                now=now,
                max_age_seconds=self.settings.session.context_max_age_seconds,
                max_fragments=self.settings.session.context_max_previous_fragments,
                max_chars=self.settings.session.context_max_chars,
            )
            puntero = session.fresh_pointer(now=now)
            subject = session.subject
            document_path = session.deck.source_name if session.deck else ""
        expression = DeicticExpression(
            surface=STUDENT_REQUEST_EXPRESSION, kind=DeicticKind.VISUAL_OBJECT,
            start=0, end=0, confidence=1.0,
        )
        self.events.publish(DeicticExpressionDetected(
            occurred_at=now, session_id=session_id, expression=expression, slide=slide,
            detector=STUDENT_REQUEST_DETECTOR,
        ))
        pointed_element = self._resolve_pointer(puntero, document_path)
        clarification = Clarification.requested(
            session_id=session_id,
            slide=slide,
            trigger_fragment=frase,
            description_used="",
            recent_context=recent_context,
            pointed_element=pointed_element,
            trigger_expression=expression,
            classifier_backend=STUDENT_REQUEST_DETECTOR,
            at=now,
            prompt_ref=PromptRef('aclaracion_pizarra', 'v1', subject),
        )
        self.clarifications.save(clarification)
        self.events.publish(ClarificationRequested(
            occurred_at=now, session_id=session_id,
            clarification_id=clarification.clarification_id, slide=slide,
            pointed_element=pointed_element,
        ))
        if self.generate_callback is not None:
            self.scheduler.submit(self.generate_callback.execute, clarification.clarification_id)
        return ProcessFragmentResult(
            accepted=True, text=frase, detected=True, expression="petición del alumno",
            clarification_id=clarification.clarification_id.value,
            slide_number=slide.number,
        )
    def ask_by_student(
        self, session_id: SessionId, question: str, *, min_interval_seconds: float = 3.0
    ) -> ProcessFragmentResult:
        """Pregunta escrita por el alumno ("detallame el automata de la izquierda"). Se
        responde con la imagen de la diapositiva o de la pizarra, segun el modo. No se
        muestra al profesor: ni en su chat, ni en /alertas, ni en su conversacion."""
        pregunta = " ".join((question or "").split())[:STUDENT_QUESTION_MAX_CHARS]
        if not pregunta:
            return ProcessFragmentResult(accepted=False, reason="pregunta vacia")
        now = self.clock.now()
        with self._audio_lock:
            previa = self._student_questions.get(session_id.value)
            ahora_mono = self.clock.monotonic()
            if previa is not None and ahora_mono - previa < min_interval_seconds:
                return ProcessFragmentResult(accepted=False, reason="pregunta repetida")
            self._student_questions[session_id.value] = ahora_mono
        with self.sessions.transaction(session_id) as session:
            if not session.is_active:
                raise SessionAlreadyEnded("La clase ha terminado.")
            slide = session.current_slide
            if slide is None:
                return ProcessFragmentResult(
                    accepted=False, reason="no hay diapositiva ni pizarra activa")
            ultima = session.context.latest
            frase = ultima.normalized if ultima else ""
            recent_context = session.context.preceding_text(
                slide=slide,
                now=now,
                max_age_seconds=self.settings.session.context_max_age_seconds,
                max_fragments=self.settings.session.context_max_previous_fragments,
                max_chars=self.settings.session.context_max_chars,
            )
            puntero = session.fresh_pointer(now=now)
            subject = session.subject
            document_path = session.deck.source_name if session.deck else ""
        clarification = Clarification.requested(
            session_id=session_id,
            slide=slide,
            trigger_fragment=frase,
            description_used="",
            recent_context=recent_context,
            pointed_element=self._resolve_pointer(puntero, document_path),
            classifier_backend=STUDENT_QUESTION_DETECTOR,
            at=now,
            prompt_ref=PromptRef("pregunta_alumno", "v1", subject),
            student_question=pregunta,
        )
        self.clarifications.save(clarification)
        # Antes de publicar: los eventos de esta aclaracion no llegan al profesor.
        marcar_privada = getattr(self.events, "mark_private", None)
        if callable(marcar_privada):
            marcar_privada(clarification.clarification_id.value)
        self.events.publish(ClarificationRequested(
            occurred_at=now, session_id=session_id,
            clarification_id=clarification.clarification_id, slide=slide,
            pointed_element=clarification.pointed_element,
        ))
        if self.generate_callback is not None:
            self.scheduler.submit(self.generate_callback.execute, clarification.clarification_id)
        return ProcessFragmentResult(
            accepted=True, text=pregunta, detected=True, expression="pregunta del alumno",
            clarification_id=clarification.clarification_id.value,
            slide_number=slide.number,
        )
    def _resolve_pointer(self, puntero, document_path: str) -> str:
        if puntero is None or self.pointer_resolver is None:
            return ""
        try:
            return self.pointer_resolver.describe_point(
                document_path=document_path,
                slide_index=puntero.slide.index,
                x=puntero.x,
                y=puntero.y,
                deck_id=puntero.slide.deck_id.value,
                approximate=puntero.is_approximate,
            )
        except Exception:
            logger.debug("No se pudo resolver el elemento senalado.", exc_info=True)
            return ""
    def _resolve_text(self, command: TranscriptFragmentCommand) -> str:
        text = normalize_text(command.text)
        if text:
            return text
        if command.audio is None or self.stt is None:
            return ""
        session = self.sessions.get(command.session_id)
        if session is None:
            raise SessionNotFound(f"No existe la sesion {command.session_id}.")
        started = self.clock.monotonic()
        result = self.stt.transcribe(command.audio, context_hint="")
        elapsed_ms = (self.clock.monotonic() - started) * 1000.0
        self.telemetry.record_latency(
            "stt.transcribe",
            elapsed_ms,
            provider=result.provider or self.stt.name,
            model=result.model,
            session_id=command.session_id.value,
        )
        text = normalize_text(result.text)
        return "" if is_whisper_hallucination(text) else text
__all__ = [
    "ClarificationDebouncer",
    "DetectDeicticExpression",
    "ProcessTranscriptFragment",
]
