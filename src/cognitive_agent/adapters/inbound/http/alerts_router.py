"""Alertas para el profesor (pagina /alertas): solo lo que requiere su atencion en clase.

Se construyen a partir del registro de evidencias, que escriben el proceso del profesor y
el del alumno: "No entendi", peticiones de aclaracion del alumno, su resultado y fallos.
"Revisar luego" no aparece: es una marca silenciosa del alumno para despues de la clase.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from .dependencies import get_container

router = APIRouter(prefix="/api/alerts", tags=["alertas"])


def _sesion_activa(container):
    activas = sorted(container.sessions.list_active(), key=lambda s: s.started_at)
    return activas[-1] if activas else None


def _aclaracion(container, cid, cache):
    if not cid:
        return None
    if cid not in cache:
        from ....domain.value_objects.identifiers import ClarificationId
        try:
            cache[cid] = container.clarifications.get(ClarificationId(cid))
        except Exception:
            cache[cid] = None
    return cache[cid]


def _cid(registro) -> str | None:
    """Los eventos guardan el id como {"value": ...}; las acciones del alumno, como texto."""
    valor = registro.get("clarification_id")
    if isinstance(valor, dict):
        valor = valor.get("value")
    return valor or None


def _donde(aclaracion) -> str:
    if aclaracion is None or getattr(aclaracion, "slide", None) is None:
        return ""
    lugar = getattr(aclaracion, "place_label", None)
    if isinstance(lugar, str):
        return lugar
    if aclaracion.slide.deck_id.value.startswith("pizarra-"):
        return "Pizarra"
    return f"Diapositiva {aclaracion.slide.number}"


def _donde_corto(aclaracion) -> str:
    """Para leer de un vistazo: "Diap. 4", "Pizarra" o "Pizarra · diap. 4"."""
    largo = _donde(aclaracion)
    if largo.startswith("Diapositiva "):
        return "Diap. " + largo.removeprefix("Diapositiva ")
    if largo.startswith("Pizarra (diapositiva "):
        return "Pizarra · diap. " + largo.removeprefix("Pizarra (diapositiva ").rstrip(")")
    return largo


def _pista(tipo: str, aclaracion, error: str = "") -> str:
    """Dos o tres palabras para recordar de que se hablaba: la expresion del profesor
    ("esta flecha") o, si falla, el motivo."""
    if tipo == "fallo":
        if "foto" in error.lower():
            return "cámara apagada"
        if "tard" in error.lower() or "timeout" in error.lower():
            return "tardó demasiado"
        return "error"
    if aclaracion is None or getattr(aclaracion, "classifier_backend", "") == "alumno":
        return ""  # las peticiones del alumno no tienen expresion del profesor
    expresion = getattr(getattr(aclaracion, "trigger_expression", None), "surface", "") or ""
    expresion = " ".join(expresion.split())
    return f"«{expresion[:40]}»" if expresion else ""


def build_alerts(container, session) -> list[dict]:
    """Lista de alertas de la clase, de la mas antigua a la mas reciente."""
    evidence = getattr(container, "evidence", None)
    registros = evidence.records(session.session_id.value) if evidence is not None else []
    cache: dict = {}
    pedidas = {_cid(r) for r in registros
               if r.get("kind") == "alumno" and r.get("action") == "pedir_aclaracion"}
    alertas = []
    for n, r in enumerate(registros):
        tipo = titulo = detalle = ""
        cid = _cid(r)
        # Las preguntas escritas del alumno (y lo que haga con sus respuestas) no se
        # muestran al profesor.
        if cid and getattr(_aclaracion(container, cid, cache), "is_student_question", False) is True:
            continue
        if r.get("kind") == "alumno" and r.get("action") == "no_entendi":
            aclaracion = _aclaracion(container, cid, cache)
            tipo, titulo = "no_entendi", "Un alumno no ha entendido la aclaración"
            detalle = getattr(aclaracion, "text", "") or ""
        elif r.get("kind") == "alumno" and r.get("action") == "pedir_aclaracion":
            aclaracion = _aclaracion(container, cid, cache)
            tipo, titulo = "peticion", "Un alumno ha pedido una aclaración"
            frase = getattr(aclaracion, "trigger_fragment", "") or ""
            detalle = f"Sobre lo último que dijiste: «{frase}»" if frase else ""
        elif r.get("kind") == "evento" and r.get("name") == "ClarificationReady" and cid in pedidas:
            aclaracion = _aclaracion(container, cid, cache)
            tipo, titulo = "respuesta", "Aclaración enviada al alumno que la pidió"
            detalle = r.get("text", "") or getattr(aclaracion, "text", "") or ""
        elif r.get("kind") == "evento" and r.get("name") == "ClarificationFailed":
            aclaracion = _aclaracion(container, cid, cache)
            tipo = "fallo"
            titulo = ("No se pudo responder a la petición del alumno" if cid in pedidas
                      else "No se pudo generar una aclaración")
            error = r.get("error", "") or ""
            detalle = ("La cámara no envió la foto: actívala en la página del profesor."
                       if "foto" in error.lower() else error[:200])
        else:
            continue
        aclaracion = _aclaracion(container, cid, cache)
        alertas.append({
            # Hora al milisegundo: time.time() y datetime difieren en fracciones de
            # microsegundo y, sin redondear, el orden y el filtro "since" fallan en empates.
            "id": f"{r.get('at')}-{n}", "at": round(r.get("at") or 0, 3), "type": tipo, "title": titulo,
            "detail": detalle, "where": _donde(aclaracion),
            # Para la vista de un vistazo: lugar corto, pista breve y aclaracion (agrupar
            # los «No entendí» repetidos y marcar como enviada la petición respondida).
            "short_where": _donde_corto(aclaracion),
            "hint": _pista(tipo, aclaracion, r.get("error", "") or ""),
            "clarification_id": cid or "",
        })
    # A igualdad de hora (el reloj de Windows avanza a saltos de ~15 ms), la peticion
    # va antes que su respuesta o su fallo.
    despues = {"respuesta": 1, "fallo": 1}
    return sorted(alertas, key=lambda a: (a["at"], despues.get(a["type"], 0)))


@router.get("")
def alerts(since: float = 0.0, container=Depends(get_container)):
    """Alertas de la clase en curso posteriores a `since` (segundos epoch)."""
    session = _sesion_activa(container)
    if session is None:
        return {"session": None, "alerts": [], "repeated": None}
    todas = build_alerts(container, session)
    repetidos = None
    feedback = getattr(container, "feedback", None)
    if feedback is not None:
        cfg = container.settings.feedback
        resumen = feedback.summary(session.session_id.value, window_seconds=cfg.window_seconds,
                                   threshold=cfg.alert_threshold)
        if resumen["alert"]:
            repetidos = {"recent": resumen["recent"], "minutes": round(cfg.window_seconds / 60),
                         "text": resumen["last_clarification_text"]}
    return {
        # Sin el identificador real de la clase: esta respuesta puede salir por el tunel.
        "session": {"key": session.session_id.value[:8], "title": session.title or ""},
        "alerts": [a for a in todas if a["at"] > round(since, 3)],
        "repeated": repetidos,
    }
