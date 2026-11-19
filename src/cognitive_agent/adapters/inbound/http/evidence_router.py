"""Evidencias de cada clase para la pagina /revision: resumen, latencias y descarga .zip."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ...outbound.evidence import ETAPAS, build_summary
from .dependencies import get_container, session_id_of

router = APIRouter(prefix="/api/evidence", tags=["evidencias"])


def _todas_las_sesiones(container) -> list:
    repo = container.sessions
    refrescar = getattr(repo, "_refresh_directory", None)
    if callable(refrescar):
        refrescar()
    guardadas = getattr(repo, "_sessions", None)
    sesiones = list(guardadas.values()) if isinstance(guardadas, dict) else repo.list_active()
    return sorted(sesiones, key=lambda s: s.started_at, reverse=True)


def _summary(container, session_id: str) -> dict:
    sid = session_id_of(session_id)
    session = container.sessions.require(sid)
    evidence = getattr(container, "evidence", None)
    feedback = getattr(container, "feedback", None)
    snapshots = getattr(container, "snapshots", None)
    return build_summary(
        session=session,
        records=evidence.records(session_id) if evidence else [],
        clarifications=container.clarifications.list_for_session(sid, limit=10_000),
        snapshots=snapshots.records(session_id) if snapshots else [],
        feedback=feedback.report(session_id) if feedback else [],
    )


@router.get("/sessions")
def sessions(container=Depends(get_container)):
    salida = []
    for s in _todas_las_sesiones(container)[:200]:
        salida.append({
            "session_id": s.session_id.value,
            "title": s.title or "",
            "started_at": s.started_at.isoformat() if s.started_at else None,
            "ended_at": s.ended_at.isoformat() if s.ended_at else None,
            "active": s.is_active,
        })
    return {"sessions": salida}


@router.get("/sessions/{session_id}")
def summary(session_id: str, container=Depends(get_container)):
    return _summary(container, session_id)


class TeacherAction(BaseModel):
    action: str = Field(pattern="^(microfono_activado|microfono_desactivado|camara_activada|camara_desactivada)$")
    detail: str = Field(default="", max_length=200)


@router.post("/sessions/{session_id}/teacher")
def teacher_action(session_id: str, body: TeacherAction, container=Depends(get_container)):
    container.sessions.require(session_id_of(session_id))
    if getattr(container, "evidence", None) is not None:
        container.evidence.record(session_id, "profesor", action=body.action, detail=body.detail)
    return {"ok": True}


# ------------------------------------------------------------------------ exportacion

def _hora(ts) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] if ts else ""


def _csv(filas: list[dict], columnas: list[str]) -> str:
    buffer = io.StringIO()
    escritor = csv.DictWriter(buffer, fieldnames=columnas, extrasaction="ignore", delimiter=";")
    escritor.writeheader()
    for fila in filas:
        escritor.writerow({k: ("" if fila.get(k) is None else fila.get(k)) for k in columnas})
    return "﻿" + buffer.getvalue()  # BOM: Excel abre bien los acentos


LEEME = """Paquete de evidencias de una clase (Cognitive Agent - Pizarra)

resumen.json                Todo el resumen: sesión, contadores, latencias, aclaraciones y acciones.
latencias.csv               Una fila por aclaración con el tiempo de cada etapa en milisegundos.
latencias_resumen.csv       Media, mediana, p90, mínimo y máximo de cada etapa.
frases.csv                  Cada frase del profesor: texto, si tenía deixis y sus marcas de tiempo.
interacciones_alumno.csv    Lo que hizo cada alumno (anonimizado como Alumno 1, 2...) y cuándo.
                            En latencias.csv, rating_correct / rating_insufficient /
                            rating_wrong cuentan cuántos alumnos valoraron cada aclaración
                            como «correcta», «insuficiente» o «errónea» (la última de cada uno).
acciones_profesor.csv       Micrófono, cámara y cambios de modo Diapositiva / Pizarra, con su hora.
no_entendi.csv              Aclaraciones marcadas con «No entendí», con veces y alumnos.
conversacion.txt            Conversación profesor–IA tal como la vio el profesor.
prompts/                    Prompt exacto enviado al modelo para cada aclaración.
fotos/                      Modo pizarra: foto original, imágenes enviadas a Gemini y su registro.
registro.jsonl              Registro bruto de evidencias (eventos, frases, prompts, acciones).
telemetria.jsonl            Métricas internas de esta sesión (STT, detección, modelo).

Etapas de la latencia:
  envio_audio_ms              desde que el navegador cierra la frase hasta que llega al servidor
                              (incluye la cola de subida; no incluye la pausa que espera el VAD).
  transcripcion_deteccion_ms  Whisper + detección de la expresión deíctica + filtro JEV.
  captura_foto_ms             solo pizarra: espera a que la página del profesor envíe la foto.
  modelo_ms                   llamada al modelo (Gemini).
  generacion_ms               desde que se pide la aclaración hasta que está lista.
  entrega_alumno_ms           desde que está lista hasta que aparece en la pantalla del alumno
                              (la página del alumno consulta cada segundo).
  total_ms                    desde el fin de la frase hasta la pantalla del alumno (o hasta
                              que quedó lista, si ningún alumno la recibió).
Las horas son locales del equipo que ejecuta la aplicación.
"""


def _conversacion(container, session_id: str) -> str:
    from .classroom_router import export_conversation
    respuesta = export_conversation(session_id, container)
    return respuesta.body.decode("utf-8")


@router.get("/sessions/{session_id}/export")
def export(session_id: str, container=Depends(get_container)):
    datos = _summary(container, session_id)
    filas = datos["clarifications"]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LEEME.txt", LEEME)
        z.writestr("resumen.json", json.dumps(datos, ensure_ascii=False, indent=2, default=str))
        etapas = [k for k, _ in ETAPAS]
        z.writestr("latencias.csv", _csv(
            [{**f, "hora": _hora(f["requested_at"])} for f in filas],
            ["hora", "clarification_id", "origin", "mode", "status", "slide_number", "expression",
             "student_question", "trigger_fragment", *etapas, "total_hasta", "model", "input_tokens", "output_tokens",
             "jev_probability", "no_entendi", "rating_correct", "rating_insufficient", "rating_wrong",
             "text", "error"]))
        z.writestr("latencias_resumen.csv", _csv(
            [{"etapa": k, **v} for k, v in datos["latency"].items()],
            ["etapa", "label", "n", "media", "mediana", "p90", "min", "max"]))
        z.writestr("frases.csv", _csv(
            [{**f, "hora": _hora(f["at"]),
              "transcripcion_deteccion_ms": (int((f["processed_at"] - f["received_at"]) * 1000)
                                             if f.get("processed_at") and f.get("received_at") else None)}
             for f in datos["phrases"]],
            ["hora", "source", "text", "detected", "expression", "reason", "slide_number",
             "clarification_id", "transcripcion_deteccion_ms"]))
        z.writestr("interacciones_alumno.csv", _csv(
            [{**a, "hora": _hora(a["at"])} for a in datos["student_actions"]],
            ["hora", "student", "action", "label", "clarification_id", "detail"]))
        z.writestr("acciones_profesor.csv", _csv(
            [{**a, "hora": _hora(a["at"])} for a in datos.get("teacher_actions", [])],
            ["hora", "action", "label", "detail"]))
        z.writestr("no_entendi.csv", _csv(
            datos["feedback"], ["clarification_id", "slide_number", "count", "students",
                                "clarification_text"]))
        try:
            z.writestr("conversacion.txt", _conversacion(container, session_id))
        except Exception as exc:
            z.writestr("conversacion.txt", f"No se pudo exportar la conversación: {exc}")
        for n, f in enumerate(filas, 1):
            if f["prompt"]:
                z.writestr(f"prompts/{n:03d}-{f['mode']}-{f['clarification_id'][:8]}.txt",
                           f"Versión: {f['prompt_version']}\nModelo: {f['model']}\n"
                           f"Frase: {f['trigger_fragment']}\n\n{f['prompt']}\n\n"
                           f"--- Respuesta ---\n{f['text'] or f['error']}\n")
        snapshots = getattr(container, "snapshots", None)
        if snapshots is not None:
            for registro in snapshots.records(session_id):
                carpeta = snapshots.directory / registro["id"]
                for archivo in carpeta.glob("*"):
                    if archivo.suffix in {".jpg", ".json"}:
                        z.write(archivo, f"fotos/{registro['id']}/{archivo.name}")
        evidence = getattr(container, "evidence", None)
        if evidence is not None:
            z.writestr("registro.jsonl", evidence.raw(session_id))
        z.writestr("telemetria.jsonl", _telemetria(container, session_id))
    titulo = "".join(c if c.isalnum() else "-" for c in (datos["session"]["title"] or "clase"))[:40]
    fecha = _hora(datos["session"]["started_at"])[:10]
    nombre = f"evidencias-{fecha}-{titulo}-{session_id[:8]}.zip"
    return Response(content=buffer.getvalue(), media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{nombre}"', "Cache-Control": "no-store"})


def _telemetria(container, session_id: str) -> str:
    """Lineas de telemetria de esta sesion (alli el id va anonimizado con sha256)."""
    try:
        path = container.settings.telemetry_file
    except Exception:
        return ""
    if not path.is_file():
        return ""
    huellas = {session_id, hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:12]}
    salida = []
    with path.open(encoding="utf-8") as f:
        for linea in f:
            try:
                if json.loads(linea).get("session_id") in huellas:
                    salida.append(linea if linea.endswith("\n") else linea + "\n")
            except ValueError:
                continue
    return "".join(salida)
