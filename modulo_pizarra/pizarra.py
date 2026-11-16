from __future__ import annotations
import io
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence
import numpy as np
from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError
from cognitive_agent.adapters.outbound.llm.base import ChatResponse
from cognitive_agent.adapters.outbound.llm.gemini import GeminiChatModel, _usage
from cognitive_agent.domain.services.clarification_validator import ClarificationValidator
from cognitive_agent.domain.value_objects.deictic import DeicticDetection
from cognitive_agent.domain.value_objects.subject import Subject
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
MAX_BOARD_SIDE = 1600
ZOOM_FRACTION = 0.35
ZOOM_SIDE = 768
JPEG_QUALITY = 90
MIN_BOARD_AREA = 400.0
Point = tuple[float, float]
class WhiteboardError(ValueError):
    pass
def whiteboard_applies(*, pdf_loaded: bool, calibrated: bool) -> bool:
    return not pdf_loaded and calibrated
@dataclass(frozen=True, slots=True)
class BoardPointer:
    x: float
    y: float
    source: str = "gesture"  
    def __post_init__(self) -> None:
        if not (-0.05 <= self.x <= 1.05 and -0.05 <= self.y <= 1.05):
            raise WhiteboardError(f"El punto señalado queda fuera de la pizarra: ({self.x}, {self.y})")
    @property
    def approximate(self) -> bool:
        return self.source != "manual"
    def to_pixels(self, size: tuple[int, int]) -> Point:
        width, height = size
        return (
            min(max(self.x, 0.0), 1.0) * (width - 1),
            min(max(self.y, 0.0), 1.0) * (height - 1),
        )
def validate_corners(corners: Sequence[Point], size: tuple[int, int]) -> tuple[Point, ...]:
    if len(corners) != 4:
        raise WhiteboardError("Se necesitan las cuatro esquinas de la pizarra.")
    points = tuple((float(x), float(y)) for x, y in corners)
    width, height = size
    if any(not (-2 <= x <= width + 2 and -2 <= y <= height + 2) for x, y in points):
        raise WhiteboardError("Las esquinas quedan fuera de la imagen; repite la calibración.")
    area = 0.0
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = points[i], points[(i + 1) % 4], points[(i + 2) % 4]
        if (bx - ax) * (cy - by) - (by - ay) * (cx - bx) <= 0:
            raise WhiteboardError(
                "Las esquinas no siguen el orden ↖ ↗ ↘ ↙ o no forman un cuadrilátero convexo."
            )
        area += ax * by - bx * ay
    if abs(area) / 2 < MIN_BOARD_AREA:
        raise WhiteboardError("La zona calibrada es demasiado pequeña.")
    return points
def board_size(corners: Sequence[Point]) -> tuple[int, int]:
    tl, tr, br, bl = (np.asarray(p, dtype=float) for p in corners)
    width = (np.linalg.norm(tr - tl) + np.linalg.norm(br - bl)) / 2
    height = (np.linalg.norm(bl - tl) + np.linalg.norm(br - tr)) / 2
    scale = min(1.0, MAX_BOARD_SIDE / max(width, height))
    return max(1, round(width * scale)), max(1, round(height * scale))
def _perspective_coefficients(corners: Sequence[Point], width: int, height: int) -> tuple[float, ...]:
    target = ((0, 0), (width, 0), (width, height), (0, height))
    rows, values = [], []
    for (x, y), (u, v) in zip(target, corners):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        values.append(u)
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        values.append(v)
    return tuple(float(c) for c in np.linalg.solve(np.array(rows, float), np.array(values, float)))
def rectify_board(frame: Image.Image, corners: Sequence[Point]) -> Image.Image:
    width, height = board_size(corners)
    return frame.convert("RGB").transform(
        (width, height),
        Image.Transform.PERSPECTIVE,
        _perspective_coefficients(corners, width, height),
        Image.Resampling.BICUBIC,
    )
def describe_position(pointer: BoardPointer) -> str:
    col = min(2, max(0, int(pointer.x * 3)))
    row = min(2, max(0, int(pointer.y * 3)))
    vertical = ("superior", "", "inferior")[row]
    if (row, col) == (1, 1):
        return "el centro de la pizarra"
    if row == 1:
        return f"el lado {('izquierdo', '', 'derecho')[col]} de la pizarra, a media altura"
    return f"la zona {vertical} {('izquierda', 'central', 'derecha')[col]} de la pizarra"
def _draw_ring(image: Image.Image, center: Point, radius: float, width: int) -> None:
    draw = ImageDraw.Draw(image)
    cx, cy = center
    box = (cx - radius, cy - radius, cx + radius, cy + radius)
    draw.ellipse(box, outline=(255, 255, 255), width=width + 4)
    draw.ellipse(box, outline=(230, 0, 0), width=width)
def mark_pointer(board: Image.Image, pointer: BoardPointer) -> Image.Image:
    marked = board.copy()
    radius = max(14, round(min(board.size) * 0.05))
    _draw_ring(marked, pointer.to_pixels(board.size), radius, max(3, radius // 6))
    return marked
def zoom_on_pointer(board: Image.Image, pointer: BoardPointer) -> Image.Image:
    width, height = board.size
    crop_w, crop_h = max(32, round(width * ZOOM_FRACTION)), max(32, round(height * ZOOM_FRACTION))
    px, py = pointer.to_pixels(board.size)
    left = min(max(0, round(px - crop_w / 2)), max(0, width - crop_w))
    top = min(max(0, round(py - crop_h / 2)), max(0, height - crop_h))
    zoom = board.crop((left, top, left + crop_w, top + crop_h))
    scale = ZOOM_SIDE / max(zoom.size)
    zoom = zoom.resize((round(zoom.width * scale), round(zoom.height * scale)), Image.Resampling.LANCZOS)
    _draw_ring(zoom, ((px - left) * scale, (py - top) * scale), ZOOM_SIDE * 0.12, 2)
    return zoom
def encode_jpeg(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=JPEG_QUALITY)
    return buffer.getvalue()
def open_frame(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise WhiteboardError("La captura no es una imagen válida.") from exc
    return ImageOps.exif_transpose(image)
def _load_prompt(name: str) -> str:
    text = (PROMPTS_DIR / name).read_text(encoding="utf-8")
    if text.startswith("---"):
        text = text.split("---", 2)[2]
    return text.strip()
class WhiteboardVisionModel(Protocol):
    model_id: str
    def describe_images(
        self, *, system: str, prompt: str, images: Sequence[bytes], mime_type: str = "image/jpeg"
    ) -> ChatResponse: ...
class GeminiWhiteboardModel(GeminiChatModel):
    def describe_images(
        self,
        *,
        system: str,
        prompt: str,
        images: Sequence[bytes],
        mime_type: str = "image/jpeg",
        temperature: float = 0.0,
    ) -> ChatResponse:
        from google.genai import types
        parts: list = [types.Part.from_bytes(data=image, mime_type=mime_type) for image in images]
        parts.append(prompt)
        response = self._get_client().models.generate_content(
            model=self.model_id, contents=parts, config=self._config(temperature, system)
        )
        return ChatResponse(
            text=(getattr(response, "text", "") or "").strip(),
            model=self.model_id,
            input_tokens=_usage(response, "prompt_token_count"),
            output_tokens=_usage(response, "candidates_token_count"),
        )
@dataclass(frozen=True, slots=True)
class WhiteboardClarification:
    detection: DeicticDetection
    text: str = ""
    skipped: str = ""
    error: str = ""
    images: tuple[bytes, ...] = ()
    prompt: str = ""
    model: str = ""
    latency_ms: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    truncated: bool = False
class WhiteboardClarifier:
    def __init__(self, *, detector, vision: WhiteboardVisionModel, max_words: int = 30) -> None:
        self._detector = detector
        self._vision = vision
        self._system = _load_prompt("aclaracion_pizarra.v1.md").replace("{MAX_WORDS}", str(max_words))
        self._template = _load_prompt("aclaracion_pizarra.user.v1.md")
        self._validator = ClarificationValidator(max_words=max_words)
    @property
    def detector_name(self) -> str:
        return getattr(self._detector, "name", type(self._detector).__name__)
    def clarify(
        self,
        *,
        frame: bytes,
        corners: Sequence[Point],
        utterance: str,
        pointer: BoardPointer | None = None,
        context: str = "",
        subject: Subject = Subject.GENERIC,
        force: bool = False,
    ) -> WhiteboardClarification:
        image = open_frame(frame)
        checked = validate_corners(corners, image.size)
        detection = self._detector.detect(utterance, subject=subject, context=context)
        if not detection.detected and not force:
            return WhiteboardClarification(
                detection=detection,
                skipped=detection.suppressed_by or "sin expresiones deícticas",
            )
        board = rectify_board(image, checked)
        views = [mark_pointer(board, pointer), zoom_on_pointer(board, pointer)] if pointer else [board]
        images = tuple(encode_jpeg(view) for view in views)
        prompt = self._user_prompt(detection, utterance, pointer, context, subject)
        started = time.monotonic()
        response = self._vision.describe_images(system=self._system, prompt=prompt, images=images)
        latency_ms = int((time.monotonic() - started) * 1000)
        validation = self._validator.validate(response.text)
        return WhiteboardClarification(
            detection=detection,
            text=validation.text if validation.is_valid else "",
            error="" if validation.is_valid else validation.reason,
            images=images,
            prompt=prompt,
            model=response.model,
            latency_ms=latency_ms,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            truncated=validation.truncated,
        )
    def _user_prompt(
        self,
        detection: DeicticDetection,
        utterance: str,
        pointer: BoardPointer | None,
        context: str,
        subject: Subject,
    ) -> str:
        expressions = ", ".join(
            f"«{e.surface}» ({e.kind.display_name})" for e in detection.expressions
        ) or "ninguna detectada (aclaración forzada para pruebas)"
        if pointer is None:
            pointer_text = (
                "No se ha detectado hacia dónde apunta. Localiza el referente a partir de la frase."
            )
            images_text = "1. Pizarra completa, rectificada. No tiene marcas añadidas."
        else:
            reliability = (
                "[posición aproximada, estimada a partir del gesto]"
                if pointer.approximate
                else "[marcada a mano: posición fiable]"
            )
            pointer_text = (
                f"Apunta a {describe_position(pointer)} (x={pointer.x:.2f}, y={pointer.y:.2f}; "
                f"0,0 es la esquina superior izquierda y 1,1 la inferior derecha). {reliability}"
            )
            images_text = (
                "1. Pizarra completa, rectificada. El aro rojo es una marca añadida por el sistema "
                "en el punto señalado; no forma parte de la pizarra.\n"
                "2. Ampliación de la zona señalada; el aro rojo fino rodea el punto señalado."
            )
        values = {
            "SUBJECT": subject.display_name,
            "POINTER": pointer_text,
            "DEICTIC_EXPRESSION": expressions,
            "SPEAKER_UTTERANCE": utterance.strip(),
            "RECENT_CONTEXT": context.strip() or "sin contexto previo",
            "IMAGES": images_text,
        }
        prompt = self._template
        for key, value in values.items():
            prompt = prompt.replace("{" + key + "}", value)
        return prompt
