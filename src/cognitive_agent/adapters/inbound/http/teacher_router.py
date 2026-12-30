from __future__ import annotations
import logging
import time
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from ....application.dto import (
    AudioChunk,
    ChangeSlideCommand,
    LoadDeckCommand,
    RenameSessionCommand,
    StartSessionCommand,
    TranscriptFragmentCommand,
)
from ....domain.errors import SessionNotFound
from ....domain.services.deictic_detection_service import DeicticDetectionService
from ....domain.value_objects.pointer import POINTER_SOURCES
from ....domain.value_objects.subject import Subject
from ....domain.value_objects.transcript import is_whisper_hallucination, normalize_text
from ....infrastructure.dependency_injection.container import Container
from .dependencies import get_container, session_id_of
from .schemas import (
    ChangeSlideBody,
    LoadDeckBody,
    RenameSessionBody,
    StartSessionBody,
    TranscriptBody,
    fragment_payload,
    session_payload,
    slide_payload,
)
router = APIRouter(prefix="/api/teacher", tags=["profesor"])
logger = logging.getLogger(__name__)
def finalizar_clases_abiertas(container, motivo: str) -> int:
    """Finaliza las clases que siguen abiertas. Solo hay una clase a la vez: si no, la
    proyeccion, el alumno y Revision seguirian a una clase que el profesor ya no ve
    (pasa al cerrar la aplicacion o recargar /profesor sin pulsar "Finalizar clase")."""
    finalizadas = 0
    for sesion in container.sessions.list_active():
        try:
            container.end_session.execute(sesion.session_id)
            finalizadas += 1
        except Exception:
            logger.exception("No se pudo finalizar la clase %s", sesion.session_id.value)
    if finalizadas:
        logger.info("Finalizadas %d clases que seguian abiertas (%s).", finalizadas, motivo)
    return finalizadas
def _registrar_frase(container, session_id: str, source: str, received_at: float, result,
                     client_ended_at: float | None = None) -> None:
    """Evidencia de cada frase: marcas de tiempo para medir la latencia de punta a punta."""
    evidence = getattr(container, "evidence", None)
    if evidence is None or not result.accepted:
        return
    try:
        evidence.record(
            session_id, "frase", at=received_at, source=source, text=result.text,
            detected=result.detected, expression=result.expression, reason=result.reason,
            clarification_id=result.clarification_id, slide_number=result.slide_number,
            client_ended_at=client_ended_at, received_at=received_at, processed_at=time.time(),
        )
    except Exception:
        logger.exception("No se pudo guardar la evidencia de la frase")
_preview_rules = DeicticDetectionService(suppressors=())
@router.post("/sessions", status_code=201)
def start_session(body: StartSessionBody, container: Container = Depends(get_container)):
    finalizar_clases_abiertas(container, "nueva clase")
    view = container.start_session.execute(
        StartSessionCommand(
            subject=Subject.parse(body.subject),
            title=body.title,
            access_key=body.access_key,
        )
    )
    return session_payload(view)
@router.get("/sessions/{session_id}")
def get_session(session_id: str, container: Container = Depends(get_container)):
    return session_payload(container.get_session.execute(session_id_of(session_id)))
@router.patch("/sessions/{session_id}")
def rename_session(
    session_id: str, body: RenameSessionBody, container: Container = Depends(get_container)
):
    view = container.rename_session.execute(
        RenameSessionCommand(session_id=session_id_of(session_id), title=body.title)
    )
    return session_payload(view)
@router.post("/sessions/{session_id}/end")
def end_session(session_id: str, container: Container = Depends(get_container)):
    return session_payload(container.end_session.execute(session_id_of(session_id)))
@router.post("/sessions/{session_id}/deck")
def load_deck(session_id: str, body: LoadDeckBody, container: Container = Depends(get_container)):
    view = container.load_deck.execute(
        LoadDeckCommand(
            session_id=session_id_of(session_id),
            deck_id=body.deck_id,
            slide_count=body.slide_count,
            title=body.title,
            source_name=body.source_name,
        )
    )
    _cambiar_modo(container, session_id, "diapositiva", motivo="PDF cargado")
    return slide_payload(view)
@router.post("/sessions/{session_id}/slide")
def change_slide(
    session_id: str, body: ChangeSlideBody, container: Container = Depends(get_container)
):
    view = container.change_slide.execute(
        ChangeSlideCommand(
            session_id=session_id_of(session_id), index=body.index, delta=body.delta
        )
    )
    return slide_payload(view)
@router.post("/sessions/{session_id}/slide/next")
def next_slide(session_id: str, container: Container = Depends(get_container)):
    view = container.change_slide.execute(
        ChangeSlideCommand(session_id=session_id_of(session_id), delta=1)
    )
    return slide_payload(view)
@router.post("/sessions/{session_id}/slide/previous")
def previous_slide(session_id: str, container: Container = Depends(get_container)):
    view = container.change_slide.execute(
        ChangeSlideCommand(session_id=session_id_of(session_id), delta=-1)
    )
    return slide_payload(view)
@router.post("/sessions/{session_id}/transcript")
def submit_transcript(
    session_id: str, body: TranscriptBody, container: Container = Depends(get_container)
):
    recibida = time.time()
    result = container.process_fragment.execute(
        TranscriptFragmentCommand(session_id=session_id_of(session_id), text=body.text)
    )
    _registrar_frase(container, session_id, "texto", recibida, result)
    return fragment_payload(result)
@router.post("/sessions/{session_id}/audio")
async def submit_audio(
    session_id: str,
    file: UploadFile = File(...),
    container: Container = Depends(get_container),
    ended_at: float | None = Form(default=None),
):
    recibida = time.time()
    data = await file.read()
    command = TranscriptFragmentCommand(
        session_id=session_id_of(session_id),
        audio=AudioChunk(
            data=data, mime_type=file.content_type or "audio/wav"
        ),
    )
    result = await run_in_threadpool(container.process_fragment.execute, command)
    # ended_at: milisegundos epoch en que el navegador cerro la frase (mismo equipo).
    fin = ended_at / 1000.0 if isinstance(ended_at, (int, float)) else None
    if fin is not None and abs(fin - recibida) > 120:  # otro equipo con el reloj desfasado
        fin = None
    _registrar_frase(container, session_id, "voz", recibida, result, fin)
    return fragment_payload(result)
def _preview_audio(container: Container, session_id: str, audio: AudioChunk) -> dict:
    resolved_session_id = session_id_of(session_id)
    session = container.sessions.get(resolved_session_id)
    if session is None:
        raise SessionNotFound(f"No existe la sesion {resolved_session_id}.")
    transcription = container.stt.transcribe(audio, context_hint="")
    text = normalize_text(transcription.text)
    if not text or is_whisper_hallucination(text):
        return {"text": "", "detected": False, "expression": ""}
    detection = _preview_rules.detect(text)
    expression = detection.primary
    return {
        "text": text,
        "detected": detection.detected,
        "expression": expression.surface if expression else "",
    }
@router.post("/sessions/{session_id}/audio/preview")
async def preview_audio(
    session_id: str,
    file: UploadFile = File(...),
    container: Container = Depends(get_container),
):
    data = await file.read()
    audio = AudioChunk(data=data, mime_type=file.content_type or "audio/wav")
    return await run_in_threadpool(_preview_audio, container, session_id, audio)
@router.post("/sessions/{session_id}/deck/upload")
async def upload_deck(
    session_id: str,
    file: UploadFile = File(...),
    container: Container = Depends(get_container),
):
    import tempfile
    from pathlib import Path
    if container.documents is None:
        raise HTTPException(
            status_code=501,
            detail="La subida de PDF requiere el extra [documents] (PyMuPDF).",
        )
    sid = session_id_of(session_id)
    session = container.sessions.require(sid)
    import hashlib
    suffix = Path(file.filename or "presentacion.pdf").suffix or ".pdf"
    datos = await file.read()
    # Un archivo por contenido: con un nombre fijo por clase, un segundo PDF sobrescribia
    # al primero y se seguian viendo sus imagenes (cache por ruta) y su preprocesado,
    # aun en marcha, pasaba a leer el PDF nuevo. En Windows, ademas, podia estar abierto.
    huella = hashlib.sha256(datos).hexdigest()[:16]
    destination = Path(tempfile.gettempdir()) / f"ca_deck_{sid.value}_{huella}{suffix}"
    if not destination.exists():
        destination.write_bytes(datos)
    info = container.documents.open_deck(destination, profile=session.subject.value)
    view = container.load_deck.execute(
        LoadDeckCommand(
            session_id=sid,
            deck_id=info.deck_id,
            slide_count=info.slide_count,
            title=info.title,
            source_name=info.path,
        )
    )
    # Con un PDF nuevo se vuelve a aclarar desde las diapositivas.
    _cambiar_modo(container, sid.value, "diapositiva", motivo="PDF subido")
    progress = None
    if container.precompute is not None:
        progress = container.precompute.enqueue(
            deck_id=info.deck_id,
            slide_count=info.slide_count,
            document_path=info.path,
            subject=session.subject,
        )
    return {
        **slide_payload(view),
        "deck_id": info.deck_id,
        "precompute": (
            {"percent": progress.percent, "status": progress.as_text()} if progress else None
        ),
    }
@router.get("/sessions/{session_id}/slide/image")
def slide_image(session_id: str, hd: bool = False, container: Container = Depends(get_container)):
    from fastapi.responses import FileResponse
    sesion = container.sessions.require(session_id_of(session_id))
    if container.documents is None or sesion.deck is None or sesion.current_slide is None:
        raise HTTPException(status_code=404, detail="No hay diapositiva que mostrar.")
    try:
        # hd: version para el proyector (unos 2200-2900 px de ancho segun el PDF).
        ruta = (container.documents.render_slide(
                    sesion.deck.source_name, sesion.current_slide.index, scale=3.0)
                if hd else container.documents.render_slide(
                    sesion.deck.source_name, sesion.current_slide.index))
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"No se pudo renderizar: {exc}") from exc
    return FileResponse(ruta, media_type="image/png")
# Ultimo clic de cada clase ({x, y, at, index}). Un clic de la ventana de proyeccion
# (tambien desde otro equipo) debe dejar la marca en /profesor; el movimiento no.
_ULTIMOS_CLICS: dict[str, dict] = {}
@router.post("/sessions/{session_id}/pointer")
async def update_pointer(
    session_id: str, request: Request, container: Container = Depends(get_container)
):
    cuerpo = await request.json()
    if not isinstance(cuerpo, dict):
        raise HTTPException(status_code=400, detail="Coordenadas no validas.")
    try:
        x = float(cuerpo.get("x"))
        y = float(cuerpo.get("y"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Coordenadas no validas.") from None
    if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
        return {"ok": False, "detail": "Fuera de la diapositiva."}
    origen = str(cuerpo.get("source") or "mouse")
    if origen not in POINTER_SOURCES:
        raise HTTPException(status_code=400, detail="Origen de puntero no valido.")
    sid = session_id_of(session_id)
    with container.sessions.transaction(sid) as sesion:
        posicion = sesion.point_at(x, y, at=container.clock.now(), source=origen)
    if posicion is not None and cuerpo.get("click") is True:
        _ULTIMOS_CLICS[sid.value] = {"x": x, "y": y, "at": round(time.time(), 3),
                                     "index": posicion.slide.index}
    return {"ok": posicion is not None}
@router.get("/sessions/{session_id}/projection")
def projection_state(session_id: str, container: Container = Depends(get_container)):
    """Estado minimo para la ventana /proyeccion: que diapositiva mostrar y el puntero.
    No incluye nada privado (avisos, chat, aclaraciones): eso solo va a /profesor."""
    session = container.sessions.require(session_id_of(session_id))
    deck_id = session.deck.deck_id.value if session.deck else ""
    slide = session.current_slide
    pointer = None
    p = session.pointer
    if p is not None and slide is not None and p.slide == slide:
        try:
            edad = (container.clock.now() - p.at).total_seconds()
        except (TypeError, AttributeError):
            edad = None
        if edad is not None and edad <= 2.0:
            pointer = {"x": p.x, "y": p.y, "source": p.source}
    return {
        "session_id": session.session_id.value,
        "active": session.is_active,
        "has_slides": session.has_deck and not deck_id.startswith("pizarra-"),
        "deck": deck_id,
        "index": slide.index if slide else None,
        "count": session.slide_count,
        "label": session.slide_label,
        "pointer": pointer,
        "click": _clic_reciente(session.session_id.value, slide),
    }
def _clic_reciente(session_id: str, slide) -> dict | None:
    clic = _ULTIMOS_CLICS.get(session_id)
    if not clic or slide is None or clic["index"] != slide.index or time.time() - clic["at"] > 10:
        return None
    return {"x": clic["x"], "y": clic["y"], "at": clic["at"]}
# ---------------------------------------------------------------- modo de las aclaraciones
# "diapositiva": lo de siempre (desde el PDF si la descripcion esta lista; si no, foto).
# "pizarra": siempre desde la foto de la camara. No toca la diapositiva actual ni la
# proyeccion: solo de donde sale la aclaracion.
class ClarificationModeBody(BaseModel):
    mode: str = Field(pattern="^(diapositiva|pizarra)$")


def _cambiar_modo(container, session_id: str, modo: str, *, motivo: str = "") -> bool:
    tienda = getattr(container, "clarification_mode", None)
    if tienda is None:
        return False
    anterior = tienda.set(session_id, modo)
    if anterior == modo:
        return False
    logger.info("Modo de aclaracion de %s: %s -> %s %s", session_id, anterior, modo, motivo)
    evidence = getattr(container, "evidence", None)
    if evidence is not None:
        evidence.record(session_id, "profesor", action=f"modo_{modo}", detail=motivo)
    return True


def _modo_payload(container, session_id: str) -> dict:
    session = container.sessions.require(session_id_of(session_id))
    deck = session.deck
    con_pdf = deck is not None and not deck.deck_id.value.startswith("pizarra-")
    tienda = getattr(container, "clarification_mode", None)
    if not con_pdf:
        modo = "pizarra"  # sin PDF solo existe la pizarra, como siempre
    else:
        modo = tienda.get(session_id) if tienda is not None else "diapositiva"
    return {"mode": modo, "has_slides": con_pdf, "available": tienda is not None and con_pdf}


@router.get("/sessions/{session_id}/clarification-mode")
def get_clarification_mode(session_id: str, container: Container = Depends(get_container)):
    return _modo_payload(container, session_id)


@router.put("/sessions/{session_id}/clarification-mode")
def set_clarification_mode(session_id: str, body: ClarificationModeBody,
                           container: Container = Depends(get_container)):
    estado = _modo_payload(container, session_id)
    if not estado["available"]:
        raise HTTPException(status_code=409, detail="Sin PDF cargado: las aclaraciones ya salen de la pizarra.")
    _cambiar_modo(container, session_id, body.mode, motivo="profesor")
    return _modo_payload(container, session_id)


@router.get("/sessions/{session_id}/feedback")
def clarification_feedback(session_id: str, container: Container = Depends(get_container)):
    """Cuantas veces han pulsado los alumnos "No entendi" en la ventana configurada."""
    sid = session_id_of(session_id)
    container.sessions.require(sid)
    cfg = container.settings.feedback
    if container.feedback is None:
        return {"total": 0, "recent": 0, "alert": False, "threshold": cfg.alert_threshold,
                "window_seconds": cfg.window_seconds}
    return container.feedback.summary(
        sid.value, window_seconds=cfg.window_seconds, threshold=cfg.alert_threshold
    )
@router.get("/sessions/{session_id}/feedback/report")
def clarification_feedback_report(session_id: str, container: Container = Depends(get_container)):
    """Resumen para el final de la clase: aclaraciones marcadas como "No entendi" y las
    que los alumnos marcaron para "Revisar luego"."""
    sid = session_id_of(session_id)
    container.sessions.require(sid)
    items = container.feedback.report(sid.value) if container.feedback is not None else []
    revisar = getattr(container, "review_marks", None)
    review_items = revisar.report(sid.value) if revisar is not None else []
    _con_origen(container, items)
    _con_origen(container, review_items)
    return {"items": items, "total": sum(i["count"] for i in items),
            "review_items": review_items}
def _con_origen(container, items: list[dict]) -> None:
    """Anade a cada aclaracion si salio de la diapositiva o de la pizarra y que dijo el profesor."""
    from ....domain.value_objects.identifiers import ClarificationId
    for item in items:
        aclaracion = None
        try:
            aclaracion = container.clarifications.get(ClarificationId(item["clarification_id"]))
        except Exception:
            pass
        ref = getattr(aclaracion, "prompt_ref", None)
        # Las aclaraciones por foto usan el prompt aclaracion_pizarra: su "diapositiva" es ficticia.
        item["source"] = "pizarra" if ref is not None and ref.name == "aclaracion_pizarra" else "diapositiva"
        item["trigger_fragment"] = getattr(aclaracion, "trigger_fragment", "") or ""
@router.get("/sessions/{session_id}/precompute")
def precompute_status(session_id: str, container: Container = Depends(get_container)):
    sid = session_id_of(session_id)
    session = container.sessions.require(sid)
    if container.precompute is None or session.deck is None:
        return {"available": False, "percent": 0.0, "status": "Preproceso no disponible."}
    progress = container.precompute.progress(
        session.deck.deck_id.value, session.deck.slide_count
    )
    # Cuántas descripciones vienen del conversor PDF→HTML accesible (accesibilidad_pdf).
    from ....adapters.outbound.documents.converter_source import is_converter_description
    from ....domain.value_objects.identifiers import DeckId, SlideIdentifier
    del_conversor = 0
    for index in range(session.deck.slide_count):
        try:
            if is_converter_description(container.descriptions.get(
                    SlideIdentifier(DeckId(session.deck.deck_id.value), index))):
                del_conversor += 1
        except Exception:
            break
    estado = progress.as_text()
    if del_conversor:
        estado += (f" Descripciones del conversor accesible: {del_conversor} de "
                   f"{session.deck.slide_count}.")
    return {
        "available": True,
        "converter": del_conversor,
        "percent": progress.percent,
        "ready": progress.ready,
        "failed": progress.failed,
        "pending": progress.pending,
        "total": progress.total,
        "complete": progress.is_complete,
        "status": estado,
    }
@router.post("/sessions/{session_id}/precompute/retry")
def precompute_retry(session_id: str, container: Container = Depends(get_container)):
    sid = session_id_of(session_id)
    session = container.sessions.require(sid)
    if container.precompute is None or session.deck is None:
        raise HTTPException(status_code=409, detail="No hay presentacion que reprocesar.")
    progress = container.precompute.enqueue(
        deck_id=session.deck.deck_id.value,
        slide_count=session.deck.slide_count,
        document_path=session.deck.source_name,
        subject=session.subject,
        only_failed=True,
    )
    return {"percent": progress.percent, "status": progress.as_text()}
@router.get("/prompts")
def list_prompts(container: Container = Depends(get_container)):
    available = container.prompts.available()
    subjects = {}
    for name in available:
        getter = getattr(container.prompts, "subjects_for", None)
        subjects[name] = getter(name) if callable(getter) else []
    return {"prompts": available, "subjects": subjects}
@router.get("/prompts/{name}")
def get_prompt(
    name: str,
    subject: str = "generic",
    version: str | None = None,
    container: Container = Depends(get_container),
):
    raw = getattr(container.prompts, "raw_text", None)
    parsed_subject = Subject.parse(subject)
    ref = container.prompts.ref(name, subject=parsed_subject, version=version)
    return {
        "name": name,
        "subject": parsed_subject.value,
        "version": ref.version,
        "reference": str(ref),
        "text": raw(name, subject=parsed_subject, version=version) if callable(raw) else "",
    }
