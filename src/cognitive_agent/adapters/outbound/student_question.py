"""Preguntas escritas por el alumno ("detallame el automata de la izquierda").

Se responden con la IMAGEN de lo que se muestra en clase: la diapositiva (con su
descripcion como ayuda) o, en modo Pizarra, la foto rectificada con la calibracion actual.
La descripcion en texto de la diapositiva suele ser un resumen; la imagen permite detallar.
"""
from __future__ import annotations

import logging
import time
from typing import Callable

from cognitive_agent.application.dto import GeneratedClarification
from cognitive_agent.domain.errors import ClarificationGenerationFailed
from modulo_pizarra.pizarra import (
    BoardPointer,
    _load_prompt,
    describe_position,
    encode_jpeg,
    mark_pointer,
    open_frame,
    rectify_board,
    validate_corners,
    zoom_on_pointer,
)

logger = logging.getLogger(__name__)

PROMPT_VERSION = "pregunta_alumno.v1"
MAX_HISTORY = 3


class StudentQuestionGenerator:
    name = "student-question"

    def __init__(self, *, vision, snapshots, mode_of: Callable[[str], str] | None = None,
                 slide_image: Callable[[object], bytes | None] | None = None,
                 history_of: Callable[[object], list[tuple[str, str]]] | None = None,
                 evidence=None, max_words: int = 30):
        self.vision = vision
        self.snapshots = snapshots
        self.mode_of = mode_of
        self.slide_image = slide_image
        self.history_of = history_of
        self.evidence = evidence
        self.max_words = max_words
        self._system = _load_prompt("pregunta_alumno.v1.md").replace("{MAX_WORDS}", str(max_words))
        self._template = _load_prompt("pregunta_alumno.user.v1.md")

    # ------------------------------------------------------------------ generar
    def generate(self, context) -> GeneratedClarification:
        sid = context.session_id.value
        pizarra = self.mode_of is not None and self.mode_of(sid) == "pizarra"
        imagen = None if pizarra or self.slide_image is None else self._imagen_diapositiva(context)
        if imagen is not None:
            return self._responder(context, images=(imagen,), mime_type="image/png",
                                   source=f"Diapositiva {context.slide_number} de {context.slide_count}.",
                                   pointer=context.pointed_element or "sin punto señalado",
                                   description=context.slide_description or "sin descripción disponible",
                                   images_text="1. Imagen de la diapositiva que se está proyectando.",
                                   mode="pregunta-diapositiva")
        return self._desde_la_foto(context)

    def _imagen_diapositiva(self, context) -> bytes | None:
        try:
            return self.slide_image(context)
        except Exception:
            logger.exception("No se pudo obtener la imagen de la diapositiva; se usa la camara")
            return None

    def _desde_la_foto(self, context) -> GeneratedClarification:
        pedida = time.monotonic()
        item = self.snapshots.capture(context.session_id.value)
        record = {"utterance": context.student_question, "created_at": time.time(),
                  "status": "processing", "clarification": "", "error": "",
                  "clarification_id": context.clarification_id,
                  "capture_ms": int((time.monotonic() - pedida) * 1000)}
        self.snapshots.save(item, record)
        try:
            image = open_frame(item.frame)
            board = item.board or {}
            corners = board.get("corners")
            if corners:
                corners = [(p["x"] * image.width, p["y"] * image.height) for p in corners]
            else:
                corners = [(0, 0), (image.width, 0), (image.width, image.height), (0, image.height)]
            pointer = BoardPointer(**board["pointer"]) if board.get("pointer") else None
            rectificada = rectify_board(image, validate_corners(corners, image.size))
            if pointer is not None:
                vistas = [mark_pointer(rectificada, pointer), zoom_on_pointer(rectificada, pointer)]
                images_text = ("1. Pizarra completa, rectificada. El aro rojo es una marca del sistema "
                               "en el punto que señala el profesor.\n2. Ampliación de esa zona.")
                pointer_text = f"Apunta a {describe_position(pointer)} de la pizarra."
            else:
                vistas = [rectificada]
                images_text = "1. Pizarra completa, rectificada. No tiene marcas añadidas."
                pointer_text = "sin punto señalado"
            images = tuple(encode_jpeg(v) for v in vistas)
            generado = self._responder(context, images=images, mime_type="image/jpeg",
                                       source="Pizarra (foto de la cámara, rectificada).",
                                       pointer=pointer_text,
                                       description="no hay: es la pizarra",
                                       images_text=images_text, mode="pregunta-pizarra")
            record.update(status="ready", clarification=generado.text, model=generado.model,
                          latency_ms=generado.latency_ms)
            self.snapshots.save(item, record, images)
            return generado
        except Exception as exc:
            record.update(status="error", error=str(exc))
            self.snapshots.save(item, record)
            raise

    def _responder(self, context, *, images, mime_type, source, pointer, description,
                   images_text, mode) -> GeneratedClarification:
        prompt = self.user_prompt(context, source=source, pointer=pointer,
                                  description=description, images_text=images_text)
        if self.evidence is not None:
            try:
                self.evidence.record(context.session_id.value, "prompt",
                                     clarification_id=context.clarification_id, mode=mode,
                                     slide_number=context.slide_number, prompt_version=PROMPT_VERSION,
                                     prompt=f"{self._system}\n\n{prompt}")
            except Exception:
                logger.exception("No se pudo guardar el prompt de la pregunta como evidencia")
        empezada = time.monotonic()
        respuesta = self.vision.describe_images(system=self._system, prompt=prompt,
                                                images=images, mime_type=mime_type)
        texto = (getattr(respuesta, "text", "") or "").strip()
        if not texto:
            raise ClarificationGenerationFailed("El modelo no respondió a la pregunta.")
        return GeneratedClarification(
            text=texto, model=getattr(respuesta, "model", "") or "",
            # Sin "/": la aclaracion conserva este nombre de prompt y se reconoce como pregunta.
            prompt_version=PROMPT_VERSION,
            input_tokens=getattr(respuesta, "input_tokens", None),
            output_tokens=getattr(respuesta, "output_tokens", None),
            latency_ms=int((time.monotonic() - empezada) * 1000),
        )

    # ------------------------------------------------------------------ prompt
    def user_prompt(self, context, *, source, pointer, description, images_text) -> str:
        historial = self.history_of(context) if self.history_of is not None else []
        historial_texto = "\n".join(
            f"- Alumno: {q}\n  Respuesta: {a}" for q, a in historial[-MAX_HISTORY:]
        ) or "ninguna"
        valores = {
            "SUBJECT": context.subject.display_name,
            "SOURCE": source,
            "QUESTION": context.student_question.strip(),
            "HISTORY": historial_texto,
            "SPEAKER_UTTERANCE": context.utterance.strip() or "todavía no ha dicho nada",
            "RECENT_CONTEXT": context.recent_context.strip() or "sin contexto previo",
            "POINTER": pointer,
            "SLIDE_DESCRIPTION": description,
            "IMAGES": images_text,
        }
        prompt = self._template
        for clave, valor in valores.items():
            prompt = prompt.replace("{" + clave + "}", valor)
        return prompt
