from __future__ import annotations
import argparse
import base64
import json
import logging
import os
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from cognitive_agent.adapters.outbound.classification import (
    JevDeicticClassifier,
    NimbleDeicticClassifier,
    RulesThenClassifierDeicticDetector,
    SklearnDeicticClassifier,
)
from cognitive_agent.adapters.outbound.llm.base import LlmUnavailable
from cognitive_agent.adapters.outbound.llm.detector import RuleBasedDeicticDetector
from cognitive_agent.domain.services.deictic_detection_service import DeicticDetectionService
from cognitive_agent.domain.value_objects.subject import Subject
from cognitive_agent.infrastructure.config.settings import load_settings
from cognitive_agent.infrastructure.logging.setup import configure_logging
from modulo_pizarra.pizarra import (
    BoardPointer,
    GeminiWhiteboardModel,
    WhiteboardClarification,
    WhiteboardClarifier,
    WhiteboardError,
)
logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"
WEB_DIR = ROOT / "src" / "cognitive_agent" / "adapters" / "inbound" / "web"
def build_detector(settings, *, rules_only: bool = False):
    deixis = settings.deixis
    if rules_only or deixis.detector != "rules_then_classifier":
        return RuleBasedDeicticDetector(DeicticDetectionService(min_confidence=deixis.min_confidence))
    rules = RuleBasedDeicticDetector(
        DeicticDetectionService(suppressors=(), min_confidence=deixis.min_confidence)
    )
    if deixis.classifier_backend == "jev":
        classifier = JevDeicticClassifier(
            model=deixis.jev_model,
            threshold=deixis.jev_threshold,
            timeout_seconds=deixis.jev_timeout_seconds,
        )
    elif deixis.classifier_backend == "nimble":
        classifier = NimbleDeicticClassifier(
            model=deixis.nimble_model,
            threshold=deixis.nimble_threshold,
            timeout_seconds=deixis.nimble_timeout_seconds,
            base_url=settings.llm.ollama_base_url,
        )
    else:
        classifier = SklearnDeicticClassifier(
            settings.deixis_classifier_model,
            threshold=None if deixis.classifier_threshold < 0 else deixis.classifier_threshold,
        )
    if not classifier.is_available:
        logger.warning("El clasificador %s no está disponible; se usarán solo las reglas.", classifier.name)
    return RulesThenClassifierDeicticDetector(rules=rules, classifier=classifier)
def _parse_corners(raw: str) -> list[tuple[float, float]]:
    return [(float(p["x"]), float(p["y"])) for p in json.loads(raw)]
def _parse_pointer(raw: str) -> BoardPointer | None:
    if not raw.strip():
        return None
    data = json.loads(raw)
    return BoardPointer(x=float(data["x"]), y=float(data["y"]), source=str(data.get("source", "gesture")))
def _to_json(result: WhiteboardClarification) -> dict:
    detection = result.detection
    return {
        "detected": detection.detected,
        "detector": detection.detector,
        "expressions": [
            {"surface": e.surface, "kind": e.kind.display_name, "confidence": e.confidence}
            for e in detection.expressions
        ],
        "probability": detection.decision_probability,
        "threshold": detection.decision_threshold,
        "skipped": result.skipped,
        "error": result.error,
        "clarification": result.text,
        "truncated": result.truncated,
        "images": [
            "data:image/jpeg;base64," + base64.b64encode(image).decode("ascii")
            for image in result.images
        ],
        "prompt": result.prompt,
        "model": result.model,
        "latency_ms": result.latency_ms,
        "input_tokens": result.input_tokens,
        "output_tokens": result.output_tokens,
    }
def create_app(clarifier: WhiteboardClarifier, *, info: dict) -> FastAPI:
    app = FastAPI(title="Aclaración con pizarra")
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.mount("/web", StaticFiles(directory=WEB_DIR), name="web")
    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")
    @app.get("/api/estado")
    def estado() -> dict:
        return info
    @app.post("/api/aclarar")
    def aclarar(
        frame: UploadFile = File(...),
        corners: str = Form(...),
        utterance: str = Form(...),
        pointer: str = Form(""),
        context: str = Form(""),
        subject: str = Form("generic"),
        force: bool = Form(False),
    ) -> dict:
        try:
            parsed_corners = _parse_corners(corners)
            parsed_pointer = _parse_pointer(pointer)
            result = clarifier.clarify(
                frame=frame.file.read(),
                corners=parsed_corners,
                utterance=utterance,
                pointer=parsed_pointer,
                context=context,
                subject=Subject.parse(subject),
                force=force,
            )
        except WhiteboardError as exc:
            raise HTTPException(422, str(exc)) from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(422, f"Datos no válidos: {exc}") from exc
        except LlmUnavailable as exc:
            raise HTTPException(503, str(exc)) from exc
        except Exception as exc:
            logger.exception("Fallo al generar la aclaración de pizarra")
            raise HTTPException(502, f"Gemini no respondió: {type(exc).__name__}: {exc}") from exc
        return _to_json(result)
    return app
def _load_local_env() -> None:
    path = ROOT / ".env"
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)
def main(argv: list[str] | None = None) -> int:
    import uvicorn
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7870)
    parser.add_argument("--modelo", help="Modelo de Gemini (por defecto llm.clarification_model).")
    parser.add_argument(
        "--solo-reglas", action="store_true", help="Detecta la deixis solo con reglas, sin JEV ni Nimble."
    )
    args = parser.parse_args(argv)
    _load_local_env()
    settings = load_settings(root=ROOT)
    configure_logging(level=settings.logging.level, fmt=settings.logging.format)
    model_id = args.modelo or settings.llm.clarification_model
    vision = GeminiWhiteboardModel(
        model_id=model_id,
        project=settings.llm.gcp_project,
        location=settings.llm.gcp_location,
        default_timeout=settings.llm.request_timeout_seconds,
    )
    clarifier = WhiteboardClarifier(
        detector=build_detector(settings, rules_only=args.solo_reglas),
        vision=vision,
        max_words=settings.clarification.max_words,
    )
    app = create_app(clarifier, info={"modelo": model_id, "detector": clarifier.detector_name})
    logger.info("Banco de pruebas de pizarra en http://%s:%s", args.host, args.port)
    uvicorn.run(app, host=args.host, port=args.port, log_config=None)
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
