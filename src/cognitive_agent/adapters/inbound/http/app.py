from __future__ import annotations
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from ....domain.errors import DomainError
from ....infrastructure.config.settings import Settings, load_settings
from ....infrastructure.dependency_injection.container import Container, build_container
from ....infrastructure.logging.setup import configure_logging
from .dependencies import status_for
from .events_router import router as events_router
from .health_router import router as health_router
from .student_router import router as student_router
from .teacher_router import router as teacher_router
from .classroom_router import router as classroom_router
from .whiteboard_router import router as whiteboard_router
from .evidence_router import router as evidence_router
from .alerts_router import router as alerts_router
logger = logging.getLogger(__name__)
def _schedule_stt_warm_up(container: Container) -> bool:
    warm_up = getattr(container.stt, "warm_up", None)
    if not callable(warm_up):
        return False
    container.scheduler.submit(warm_up)
    return True
def create_app(
    *, settings: Settings | None = None, container: Container | None = None
) -> FastAPI:
    resolved_settings = settings or (container.settings if container else load_settings())
    configure_logging(
        level=resolved_settings.logging.level, fmt=resolved_settings.logging.format
    )
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.container = container or build_container(resolved_settings)
        if container is None:
            # Arranque real (gui.py): nadie puede retomar las clases de antes del reinicio,
            # porque /profesor no las recupera; se cierran para que no las siga nadie.
            from .teacher_router import finalizar_clases_abiertas
            finalizar_clases_abiertas(app.state.container, "arranque de la aplicacion")
        if _schedule_stt_warm_up(app.state.container):
            logger.info("Calentamiento de Whisper iniciado en segundo plano.")
        problems = app.state.container.settings.validate()
        if problems:
            logger.warning("La configuracion tiene %d problemas; ver /readyz.", len(problems))
        logger.info(
            "Cognitive Agent listo | entorno=%s llm=%s stt=%s persistencia=%s",
            resolved_settings.environment,
            resolved_settings.llm.provider,
            resolved_settings.stt.provider,
            resolved_settings.persistence.backend,
        )
        try:
            yield
        finally:
            media = getattr(app.state, 'classroom_media', None)
            if media: media.close()
            app.state.container.shutdown()
            logger.info("Cognitive Agent detenido limpiamente.")
    app = FastAPI(
        title="Cognitive Agent",
        version=__import__("cognitive_agent").__version__,
        description=(
            "Asistente accesible de aula: resuelve en tiempo real las expresiones "
            "deicticas del profesorado para alumnado ciego."
        ),
        lifespan=lifespan,
    )
    @app.exception_handler(DomainError)
    async def _domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=status_for(exc),
            content={"error": type(exc).__name__, "detail": str(exc)},
        )
    app.include_router(health_router)
    app.include_router(teacher_router)
    app.include_router(student_router)
    app.include_router(events_router)
    app.include_router(classroom_router)
    app.include_router(whiteboard_router)
    app.include_router(evidence_router)
    app.include_router(alerts_router)
    _mount_web_client(app)
    return app
def _mount_web_client(app: FastAPI) -> None:
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles
    web_dir = Path(__file__).resolve().parent.parent / "web"
    if not web_dir.is_dir():
        return
    app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")
    gesture_src = Path(os.environ.get(
        "COGNITIVE_AGENT_GESTURES_SRC",
        str(Path(__file__).resolve().parents[5] / "modulo_gestos" / "src"),
    ))
    if gesture_src.is_dir():
        app.mount("/gestures", StaticFiles(directory=str(gesture_src)), name="gestures")
    else:
        logger.warning("Módulo de gestos no encontrado en %s", gesture_src)
    # no-cache: el navegador pregunta siempre si la pagina ha cambiado (si no, recibe un
    # 304 y usa su copia). Asi una actualizacion se ve sin tener que pulsar Ctrl+F5.
    sin_cache = {"Cache-Control": "no-cache"}
    @app.get("/", include_in_schema=False)
    @app.get("/profesor", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(web_dir / "index.html", headers=sin_cache)
    @app.get("/proyeccion", include_in_schema=False)
    async def projection() -> FileResponse:
        return FileResponse(web_dir / "proyeccion.html", headers=sin_cache)
    @app.get("/alertas", include_in_schema=False)
    async def alerts_page() -> FileResponse:
        return FileResponse(web_dir / "alertas.html", headers=sin_cache)
    @app.get("/control", include_in_schema=False)
    @app.get("/revision", include_in_schema=False)
    async def control_panel() -> FileResponse:
        return FileResponse(web_dir / "control.html", headers=sin_cache)
def get_asgi_app() -> FastAPI:
    return create_app()
