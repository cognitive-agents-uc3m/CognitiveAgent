"""Registro de evidencias de cada clase, para analizarla despues (pagina /revision).

Profesor (gui.py) y alumno (student_local.py) son procesos distintos que solo comparten
el disco, asi que cada registro se anade como una linea JSON a
<data_dir>/evidencias/<session_id>.jsonl. Sin directorio se guarda en memoria (tests).

Tipos de registro ("kind"):
  evento   eventos del dominio del profesor (frase transcrita, deixis, aclaracion lista...)
  frase    cada frase recibida, con sus marcas de tiempo para medir la latencia
  prompt   prompt enviado al modelo en modo diapositiva (el de pizarra va con su foto)
  alumno   acciones del alumno (conectarse, recibir, escuchar, no entendi, descargar...)
  profesor acciones del profesor en su pagina (microfono, camara)
"""
from __future__ import annotations

import hashlib
import json
import statistics
import threading
import time
from pathlib import Path
from typing import Any

# Eventos del dominio que se guardan. Las acciones del alumno se registran aparte con
# el alumno que las hizo; las ediciones de apuntes no, porque son una por tecla.
EVENTOS_REGISTRADOS = frozenset({
    "SessionStarted", "SessionEnded", "DeckLoaded", "SlideChanged",
    "TranscriptFragmentReceived", "DeicticExpressionDetected", "DeicticExpressionDismissed",
    "ClarificationRequested", "ClarificationReady", "ClarificationFailed",
})

ACCIONES_PROFESOR = {
    "microfono_activado": "Activa el micrófono",
    "microfono_desactivado": "Desactiva el micrófono",
    "camara_activada": "Activa la cámara",
    "camara_desactivada": "Desactiva la cámara",
    "modo_pizarra": "Cambia a modo Pizarra (aclaraciones desde la cámara)",
    "modo_diapositiva": "Cambia a modo Diapositiva (aclaraciones desde el PDF)",
}

ACCIONES_ALUMNO = {
    "conectado": "Abre la página del alumno",
    "aclaracion_recibida": "Recibe una aclaración en pantalla",
    "escuchar": "Escucha la aclaración",
    "preguntar": "Escribe una pregunta",
    "pedir_aclaracion":"Pide una aclaración",
    "no_entendi": "Pulsa «No entendí»",
    "no_entendi_repetido": "Pulsa «No entendí» otra vez (ignorado)",
    "revisar_luego": "Marca la aclaración para revisarla luego",
    "valoracion_correcta": "Valora la aclaración como correcta",
    "valoracion_insuficiente": "Valora la aclaración como insuficiente",
    "valoracion_erronea": "Valora la aclaración como errónea",
    "insertar_aclaracion": "Inserta la aclaración en sus apuntes",
    "insertar_aclaracion_anterior": "Inserta una aclaración anterior en sus apuntes",
    "ir_a_notas": "Va a las notas de la diapositiva",
    "descargar_notas": "Descarga sus apuntes",
    "descargar_notas_formateadas": "Descarga sus apuntes formateados",
}

# Valoracion del alumno sobre una aclaracion (vale la ultima de cada alumno).
VALORACIONES_ACCION = {
    "valoracion_correcta": "correcta",
    "valoracion_insuficiente": "insuficiente",
    "valoracion_erronea": "erronea",
}

ETAPAS = (
    ("envio_audio_ms", "Envío del audio al servidor"),
    ("transcripcion_deteccion_ms", "Transcripción y detección de la deixis"),
    ("captura_foto_ms", "Captura de la foto (solo pizarra)"),
    ("modelo_ms", "Respuesta del modelo (Gemini)"),
    ("generacion_ms", "Generación completa de la aclaración"),
    ("entrega_alumno_ms", "Entrega en la pantalla del alumno"),
    ("total_ms", "Total: fin de la frase → alumno"),
)


def anonimo(identificador: str) -> str:
    """Huella corta y estable de un identificador de navegador del alumno."""
    return hashlib.sha256((identificador or "anonimo").encode("utf-8")).hexdigest()[:8]


class EvidenceLog:
    def __init__(self, directory: Path | None = None, *, clock=time.time):
        self._dir = Path(directory) if directory else None
        self._memory: dict[str, list[dict]] = {}
        self._lock = threading.Lock()
        self._clock = clock

    @property
    def directory(self) -> Path | None:
        return self._dir

    def _path(self, session_id: str) -> Path:
        assert self._dir is not None
        limpio = "".join(c for c in session_id if c.isalnum() or c in "-_") or "sin-sesion"
        return self._dir / f"{limpio}.jsonl"

    def record(self, session_id: str, kind: str, **data: Any) -> dict:
        registro = {"at": data.pop("at", None) or self._clock(), "kind": kind, **data}
        with self._lock:
            if self._dir is None:
                self._memory.setdefault(session_id, []).append(registro)
            else:
                self._dir.mkdir(parents=True, exist_ok=True)
                linea = json.dumps(registro, ensure_ascii=False, default=str)
                with self._path(session_id).open("a", encoding="utf-8") as f:
                    f.write(linea + "\n")
        return registro

    def records(self, session_id: str) -> list[dict]:
        if self._dir is None:
            return list(self._memory.get(session_id, []))
        path = self._path(session_id)
        if not path.exists():
            return []
        salida = []
        for linea in path.read_text(encoding="utf-8").splitlines():
            try:
                salida.append(json.loads(linea))
            except ValueError:
                continue
        return salida

    def raw(self, session_id: str) -> str:
        return "".join(json.dumps(r, ensure_ascii=False, default=str) + "\n"
                       for r in self.records(session_id))

    def attach(self, bus) -> None:
        """Guarda los eventos del dominio relevantes que publique este proceso."""
        from .events import event_to_dict

        def guardar(event) -> None:
            if event.name not in EVENTOS_REGISTRADOS:
                return
            datos = event_to_dict(event)
            datos.pop("session_id", None)
            nombre = datos.pop("event")
            ocurrido = event.occurred_at.timestamp() if event.occurred_at else None
            try:
                self.record(event.session_id.value, "evento", name=nombre, at=ocurrido, **datos)
            except Exception:  # la evidencia nunca debe romper la clase
                import logging
                logging.getLogger(__name__).exception("No se pudo guardar la evidencia %s", nombre)

        bus.subscribe(guardar)


class PromptEvidenceGenerator:
    """Envuelve el generador de diapositivas para guardar el prompt exacto que se envia."""

    def __init__(self, inner, prompts, evidence: EvidenceLog):
        self._inner = inner
        self._prompts = prompts
        self._evidence = evidence
        self.name = getattr(inner, "name", "prompted")

    def generate(self, context):
        try:
            rendered = self._prompts.render("clarification", subject=context.subject,
                                            variables=context.as_variables())
            self._evidence.record(
                context.session_id.value, "prompt",
                clarification_id=context.clarification_id, mode="diapositiva",
                slide_number=context.slide_number, prompt_version=str(rendered.ref),
                prompt="\n\n".join(p for p in (rendered.system, rendered.user) if p),
            )
        except Exception:
            import logging
            logging.getLogger(__name__).exception("No se pudo guardar el prompt como evidencia")
        return self._inner.generate(context)


# --------------------------------------------------------------------------- resumen

def _ts(valor) -> float | None:
    """Convierte datetime, ISO o epoch a segundos epoch."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    if hasattr(valor, "timestamp"):
        return valor.timestamp()
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(valor)).timestamp()
    except ValueError:
        return None


def _ms(inicio, fin) -> int | None:
    if inicio is None or fin is None:
        return None
    return int(round((fin - inicio) * 1000))


def _estadisticas(valores: list[int]) -> dict:
    if not valores:
        return {"n": 0}
    ordenados = sorted(valores)
    p90 = ordenados[min(len(ordenados) - 1, int(round(0.9 * (len(ordenados) - 1))))]
    return {
        "n": len(ordenados), "media": int(round(statistics.fmean(ordenados))),
        "mediana": int(round(statistics.median(ordenados))), "p90": p90,
        "min": ordenados[0], "max": ordenados[-1],
    }


def _modo(clarification, foto) -> str:
    if foto is not None:
        return "pizarra"
    ref = getattr(clarification, "prompt_ref", None)
    if ref is not None and getattr(ref, "name", "") == "clarification":
        return "diapositiva"
    return "pizarra" if ref is not None and getattr(ref, "name", "") == "aclaracion_pizarra" else "diapositiva"


def build_summary(*, session, records: list[dict], clarifications: list, snapshots: list[dict],
                  feedback: list[dict] | None = None) -> dict:
    """Resumen de una clase a partir de todo lo registrado. Sin E/S: facil de probar."""
    feedback = feedback or []
    frases = [r for r in records if r.get("kind") == "frase"]
    alumno = [r for r in records if r.get("kind") == "alumno"]
    prompts = {r.get("clarification_id"): r for r in records if r.get("kind") == "prompt"}
    eventos = [r for r in records if r.get("kind") == "evento"]
    fotos = {s.get("clarification_id"): s for s in snapshots if s.get("clarification_id")}
    frase_de = {f.get("clarification_id"): f for f in frases if f.get("clarification_id")}
    # Aclaraciones pedidas con el boton del alumno: su latencia empieza al pulsarlo.
    pedidas = {r.get("clarification_id"): r for r in alumno
               if r.get("action") in ("pedir_aclaracion", "preguntar") and r.get("clarification_id")}

    etiquetas: dict[str, str] = {}
    for r in alumno:
        quien = r.get("student") or "anonimo"
        etiquetas.setdefault(quien, f"Alumno {len(etiquetas) + 1}")

    entregas: dict[str, float] = {}
    for r in alumno:
        if r.get("action") == "aclaracion_recibida" and r.get("clarification_id"):
            cid = r["clarification_id"]
            entregas[cid] = min(entregas.get(cid, r["at"]), r["at"])
    # Valoracion correcta/insuficiente/erronea: vale la ultima de cada alumno sobre cada aclaracion.
    valoracion: dict[tuple[str, str], str] = {}
    for r in alumno:
        if r.get("action") in VALORACIONES_ACCION and r.get("clarification_id"):
            valoracion[(r["clarification_id"], r.get("student") or "anonimo")] = VALORACIONES_ACCION[r["action"]]
    por_valor: dict[str, dict[str, int]] = {v: {} for v in VALORACIONES_ACCION.values()}
    for (cid_v, _), valor in valoracion.items():
        por_valor[valor][cid_v] = por_valor[valor].get(cid_v, 0) + 1
    no_entendi: dict[str, int] = {}
    for item in feedback:
        no_entendi[item["clarification_id"]] = item.get("count", 0)

    filas = []
    for c in sorted(clarifications, key=lambda c: _ts(c.requested_at) or 0):
        cid = c.clarification_id.value
        foto = fotos.get(cid)
        frase = frase_de.get(cid, {})
        pedida, completada = _ts(c.requested_at), _ts(c.completed_at)
        recibida_srv = frase.get("received_at")
        fin_frase = frase.get("client_ended_at") or recibida_srv
        entregada = entregas.get(cid)
        estado = getattr(c.status, "value", str(c.status))
        modelo_ms = (foto or {}).get("latency_ms") or getattr(c, "latency_ms", None)
        pregunta = getattr(c, "student_question", "") or ""
        pedida_alumno = (cid in pedidas or getattr(c, "classifier_backend", "") == "alumno"
                         or bool(pregunta))
        if pedida_alumno and not fin_frase:
            fin_frase = (pedidas.get(cid) or {}).get("at") or pedida  # desde la pulsacion
        fila = {
            "clarification_id": cid,
            "origin": "pregunta" if pregunta else "alumno" if pedida_alumno else "profesor",
            "student_question": pregunta,
            "mode": _modo(c, foto),
            "status": estado,
            "slide_number": c.slide.number if getattr(c, "slide", None) else None,
            "trigger_fragment": c.trigger_fragment,
            "expression": ("pregunta del alumno" if pregunta else
                           "petición del alumno" if pedida_alumno else
                           c.trigger_expression.surface if c.trigger_expression else ""),
            "text": c.text or "",
            "error": c.error or "",
            "model": c.model or (foto or {}).get("model", ""),
            "input_tokens": c.input_tokens,
            "output_tokens": c.output_tokens,
            "jev_probability": c.jev_probability,
            "requested_at": pedida,
            "completed_at": completada,
            "delivered_at": entregada,
            "no_entendi": no_entendi.get(cid, 0),
            "rating_correct": por_valor["correcta"].get(cid, 0),
            "rating_insufficient": por_valor["insuficiente"].get(cid, 0),
            "rating_wrong": por_valor["erronea"].get(cid, 0),
            "listened": any(r.get("action") == "escuchar" and r.get("clarification_id") == cid
                            for r in alumno),
            "prompt": (prompts.get(cid) or {}).get("prompt") or (foto or {}).get("prompt", ""),
            "prompt_version": (prompts.get(cid) or {}).get("prompt_version")
                              or ("aclaracion_pizarra" if foto else str(c.prompt_ref or "")),
            "photo": ({"id": foto["id"], "images": ["original.jpg", *foto.get("images", [])]}
                      if foto else None),
            "envio_audio_ms": _ms(frase.get("client_ended_at"), recibida_srv),
            "transcripcion_deteccion_ms": _ms(recibida_srv, frase.get("processed_at")),
            "captura_foto_ms": (foto or {}).get("capture_ms"),
            "modelo_ms": modelo_ms,
            "generacion_ms": _ms(pedida, completada),
            "entrega_alumno_ms": _ms(completada, entregada),
            "total_ms": _ms(fin_frase, entregada or completada),
            "total_hasta": "alumno" if entregada else ("servidor" if completada else ""),
        }
        filas.append(fila)

    latencias = {clave: {"label": etiqueta,
                         **_estadisticas([f[clave] for f in filas
                                          if f["status"] == "ready" and f[clave] is not None])}
                 for clave, etiqueta in ETAPAS}
    # La transcripcion se mide en todas las frases, no solo en las que piden aclaracion.
    latencias["transcripcion_deteccion_ms"].update(_estadisticas([
        v for v in (_ms(f.get("received_at"), f.get("processed_at")) for f in frases)
        if v is not None]))

    acciones = []
    for r in alumno:
        acciones.append({
            "at": r["at"], "student": etiquetas.get(r.get("student") or "anonimo"),
            "action": r.get("action"), "label": ACCIONES_ALUMNO.get(r.get("action"), r.get("action")),
            "clarification_id": r.get("clarification_id"), "detail": r.get("detail", ""),
        })
    por_accion: dict[str, int] = {}
    for a in acciones:
        por_accion[a["action"]] = por_accion.get(a["action"], 0) + 1

    acciones_profesor = [{
        "at": r["at"], "action": r.get("action"),
        "label": ACCIONES_PROFESOR.get(r.get("action"), r.get("action")),
        "detail": r.get("detail", ""),
    } for r in records if r.get("kind") == "profesor"]

    inicio, fin = _ts(getattr(session, "started_at", None)), _ts(getattr(session, "ended_at", None))
    deck = getattr(session, "deck", None)
    estados = [f["status"] for f in filas]
    return {
        "session": {
            "session_id": session.session_id.value,
            "title": getattr(session, "title", "") or "",
            "started_at": inicio, "ended_at": fin,
            "active": fin is None,
            "duration_seconds": int(fin - inicio) if inicio and fin else None,
            "deck_title": getattr(deck, "title", "") if deck else "",
            "slide_count": getattr(session, "slide_count", 0),
            "mode": "diapositiva" if getattr(session, "has_deck", False) and
                    not str(getattr(getattr(deck, "deck_id", None), "value", "")).startswith("pizarra-")
                    else "pizarra",
        },
        "counts": {
            "frases": len(frases),
            "frases_con_deixis": sum(1 for f in frases if f.get("detected")),
            "descartadas_jev": sum(1 for e in eventos if e.get("name") == "DeicticExpressionDismissed"
                                   and e.get("jev_probability") is not None),
            "aclaraciones": len(filas),
            "aclaraciones_listas": estados.count("ready"),
            "aclaraciones_fallidas": estados.count("failed") + estados.count("timed_out"),
            "aclaraciones_descartadas": estados.count("discarded"),
            "aclaraciones_pizarra": sum(1 for f in filas if f["mode"] == "pizarra"),
            "aclaraciones_diapositiva": sum(1 for f in filas if f["mode"] == "diapositiva"),
            "entregadas_alumno": sum(1 for f in filas if f["delivered_at"]),
            "alumnos": len(etiquetas),
            "no_entendi": por_accion.get("no_entendi", 0),
            "peticiones_alumno": sum(1 for f in filas if f["origin"] == "alumno"),
            "preguntas_alumno": sum(1 for f in filas if f["origin"] == "pregunta"),
            "escuchas": por_accion.get("escuchar", 0),
            "inserciones": (por_accion.get("insertar_aclaracion", 0)
                            + por_accion.get("insertar_aclaracion_anterior", 0)),
            "para_revisar": por_accion.get("revisar_luego", 0),
            "valoraciones_correctas": sum(por_valor["correcta"].values()),
            "valoraciones_insuficientes": sum(por_valor["insuficiente"].values()),
            "valoraciones_erroneas": sum(por_valor["erronea"].values()),
            "aclaraciones_valoradas": len({cid_v for cid_v, _ in valoracion}),
        },
        "latency": latencias,
        "clarifications": filas,
        "student_actions": acciones,
        "student_action_counts": por_accion,
        "teacher_actions": acciones_profesor,
        "phrases": [{k: f.get(k) for k in ("at", "source", "text", "detected", "expression", "reason",
                                           "clarification_id", "slide_number", "client_ended_at",
                                           "received_at", "processed_at")} for f in frases],
        "feedback": feedback,
    }
