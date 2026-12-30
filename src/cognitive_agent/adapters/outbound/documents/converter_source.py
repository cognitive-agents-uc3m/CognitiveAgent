"""Descripciones desde el conversor PDF→HTML accesible (accesibilidad_pdf).

El conversor guarda cada conversión en su bucket de Google Cloud y deja un índice
por_pdf/<sha256 del PDF>.json que apunta a la última. CognitiveAgent identifica cada PDF
por esa misma huella (es el inicio del deck_id), así que al subir el PDF busca su HTML
accesible y lo usa como descripción de cada diapositiva. Las diapositivas que el HTML no
cubra, o los PDFs sin conversión, se describen como siempre.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Mapping
from urllib.parse import quote

from ....domain.services import converter_html
from ....domain.value_objects.identifiers import SlideIdentifier
from ....domain.value_objects.slide_description import (
    DescriptionFormat,
    DescriptionStatus,
    SlideDescription,
)
from ..llm.generators import _layout_elements, _positive, _summarize

logger = logging.getLogger(__name__)

SOURCE_PREFIX = "accesibilidad_pdf@"
MODEL_LABEL = "conversor accesible"


def is_converter_description(description: SlideDescription | None) -> bool:
    return bool(description and description.prompt_version.startswith(SOURCE_PREFIX))


class GcsConverterStore:
    """Lee el HTML del conversor de su bucket con las credenciales de Google del equipo."""

    def __init__(self, bucket: str, *, cache_seconds: float = 60.0, session=None) -> None:
        self._bucket = bucket.strip()
        self._cache_seconds = cache_seconds
        self._session = session
        self._cache: dict[str, tuple[float, str | None]] = {}
        self._lock = threading.Lock()

    def _get(self, name: str):
        if self._session is None:
            import google.auth
            from google.auth.transport.requests import AuthorizedSession
            credentials, _ = google.auth.default(
                scopes=["https://www.googleapis.com/auth/devstorage.read_only"])
            self._session = AuthorizedSession(credentials)
        url = (f"https://storage.googleapis.com/storage/v1/b/{quote(self._bucket, safe='')}"
               f"/o/{quote(name, safe='')}")
        return self._session.get(url, params={"alt": "media"}, timeout=20)

    def html_for(self, pdf_sha256: str) -> str | None:
        """HTML accesible del PDF con esa huella, o None si no hay conversión."""
        if not self._bucket or not pdf_sha256:
            return None
        with self._lock:
            cached = self._cache.get(pdf_sha256)
            if cached and time.monotonic() - cached[0] < self._cache_seconds:
                return cached[1]
        html = None
        try:
            pointer = self._get(f"por_pdf/{pdf_sha256}.json")
            if pointer.status_code == 200:
                data = pointer.json()
                asignatura, item = str(data.get("asignatura", "")), str(data.get("id", ""))
                if asignatura and item and "/" not in asignatura + item:
                    response = self._get(f"html/{asignatura}/{item}.html")
                    if response.status_code == 200:
                        html = response.content.decode("utf-8", errors="replace")
            elif pointer.status_code != 404:
                logger.warning("El bucket del conversor respondió %s", pointer.status_code)
        except Exception as exc:
            logger.warning("No se pudo consultar el conversor accesible: %s", exc)
            return None  # sin cache: se reintentará en la siguiente diapositiva
        if html is not None and not converter_html.has_page_marks(html):
            # Conversión anterior a las marcas de página: no se puede repartir.
            logger.info("La conversión de %s no tiene marcas de página; se ignora.", pdf_sha256[:12])
            html = None
        with self._lock:
            self._cache[pdf_sha256] = (time.monotonic(), html)
        return html


class ConverterAwareDescriptionGenerator:
    """Usa el HTML del conversor si cubre la diapositiva; si no, el generador de siempre."""

    # PrecomputeDeck le pasa la ruta del PDF: hace falta el texto de cada página para
    # repartir las secciones del conversor que abarcan varias diapositivas.
    wants_document_path = True

    def __init__(self, inner, store) -> None:
        self._inner = inner
        self._store = store
        self.name = getattr(inner, "name", "prompted")
        self._texts: dict[str, dict[int, str]] = {}
        self._lock = threading.Lock()

    def _page_texts(self, document_path: str) -> dict[int, str]:
        if not document_path:
            return {}
        with self._lock:
            cached = self._texts.get(document_path)
        if cached is not None:
            return cached
        try:
            import fitz
            with fitz.open(document_path) as document:
                texts = {i + 1: document[i].get_text() for i in range(document.page_count)}
        except Exception as exc:
            logger.warning("No se pudo leer el texto del PDF para repartir el conversor: %s", exc)
            texts = {}
        with self._lock:
            self._texts[document_path] = texts
        return texts

    def __getattr__(self, item):
        return getattr(self._inner, item)

    @staticmethod
    def _fingerprint(slide: SlideIdentifier) -> str:
        return slide.deck_id.value.split(":", 1)[0]

    def _converter(self, slide: SlideIdentifier, document_path: str = "") -> tuple[str, str] | None:
        html = self._store.html_for(self._fingerprint(slide))
        texts = self._page_texts(document_path)
        if not html or not converter_html.page_fragment(html, slide.number, texts).strip():
            return None
        return html, SOURCE_PREFIX + converter_html.content_version(html)

    def needs_refresh(self, slide: SlideIdentifier, existing: SlideDescription | None,
                      document_path: str = "") -> bool:
        """Una diapositiva ya descrita se rehace si ahora hay (otra versión de) su HTML."""
        found = self._converter(slide, document_path)
        if found is not None:
            return existing is None or existing.prompt_version != found[1]
        # Ya no la cubre (p. ej., una conversión nueva más fina): si tenía la de una versión
        # anterior del conversor, se vuelve a la descripción propia. Solo si el HTML se ha
        # podido leer: un fallo de red no debe borrar las descripciones del conversor.
        return (is_converter_description(existing)
                and self._store.html_for(self._fingerprint(slide)) is not None)

    def describe(
        self,
        *,
        slide: SlideIdentifier,
        slide_count: int,
        subject,
        image: bytes | None = None,
        pdf_page: bytes | None = None,
        layout: Mapping[str, Any] | None = None,
        document_path: str = "",
    ) -> SlideDescription:
        found = self._converter(slide, document_path)
        if found is None:
            return self._inner.describe(slide=slide, slide_count=slide_count, subject=subject,
                                        image=image, pdf_page=pdf_page, layout=layout)
        html, version = found
        content = converter_html.slide_html(
            html, slide.number, _layout_elements(layout),
            page_width=_positive(layout, "page_w"), page_height=_positive(layout, "page_h"),
            page_texts=self._page_texts(document_path),
        )
        return SlideDescription(
            slide=slide,
            content=content,
            summary=_summarize(content),
            fmt=DescriptionFormat.HTML,
            status=DescriptionStatus.READY,
            prompt_version=version,
            model=MODEL_LABEL,
            generated_at=datetime.now(timezone.utc),
        )


__all__ = ["ConverterAwareDescriptionGenerator", "GcsConverterStore", "is_converter_description"]
