"""HTML accesible del conversor (accesibilidad_pdf) repartido por diapositivas.

El conversor genera un único HTML para todo el PDF, organizado por temas. Cada <section>
lleva data-diapositivas con las páginas de las que sale ("4", "4-6", "4,7") y cada
<figure> data-diapositiva y data-figura (su orden entre los elementos visuales de la
página). Aquí se extrae el trozo de cada diapositiva y se le pegan las cajas del detector
de elementos, igual que a las descripciones propias, para que funcione el apuntado.
"""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Mapping, Sequence

from .slide_html_bboxes import (
    BBOX_SOURCE_ATTR,
    ELEMENT_ID_ATTR,
    _Element,
    _FragmentParser,
    _Text,
    _MANAGED,
    _serialize,
    annotate_html_with_bboxes,
)

PAGES_ATTR = "data-diapositivas"
FIGURE_PAGE_ATTR = "data-diapositiva"
FIGURE_ORDER_ATTR = "data-figura"
# Cajas que se pueden haber cogido de textos cercanos, no del propio elemento.
_LOOSE_SOURCES = frozenset({"text-union", "children", "inherited", "page", "visual-region"})


def _parse(html: str) -> _Element:
    parser = _FragmentParser()
    parser.feed(html or "")
    parser.close()
    return parser.root


def parse_pages(value: str | None) -> set[int]:
    """'4' -> {4}; '4-6' -> {4, 5, 6}; '4,7' -> {4, 7}. Lo que no se entienda se ignora."""
    pages: set[int] = set()
    for part in (value or "").split(","):
        start, _, end = part.strip().partition("-")
        if start.strip().isdigit():
            first = int(start)
            last = int(end) if end.strip().isdigit() else first
            if first <= last <= first + 500:
                pages.update(range(first, last + 1))
    return pages


def has_page_marks(html: str) -> bool:
    return PAGES_ATTR in (html or "")


_HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
_LISTS = frozenset({"ul", "ol"})
_WRAPPERS = frozenset({"div", "section", "article", "aside"})
_WORD = re.compile(r"[0-9a-z]+")


def _marks(node: _Element) -> set[int]:
    return parse_pages(node.attr(PAGES_ATTR)) | parse_pages(node.attr(FIGURE_PAGE_ATTR))


def _tokens(text: str) -> set[str]:
    plain = unicodedata.normalize("NFKD", (text or "").lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return {w for w in _WORD.findall(plain) if len(w) > 2}


def _text(node: Any) -> str:
    if not isinstance(node, _Element):
        return getattr(node, "text", "") or ""
    return " ".join(_text(child) for child in node.children)


class _Pages:
    """Para cada bloque sin marca propia, la página cuyo texto se le parece más. Pesa más
    lo que es propio de una página que lo que se repite en todo el capítulo."""

    def __init__(self, pages: Sequence[int], texts: Mapping[int, str]) -> None:
        self.pages = list(pages)
        self.words = {p: _tokens(texts.get(p, "")) for p in self.pages}
        total = len(self.pages)
        frecuencia: dict[str, int] = {}
        for words in self.words.values():
            for w in words:
                frecuencia[w] = frecuencia.get(w, 0) + 1
        self.weight = {w: math.log((total + 1) / f) for w, f in frecuencia.items()}

    @property
    def usable(self) -> bool:
        return any(self.words.values())

    def best(self, text: str) -> int | None:
        words = _tokens(text)
        mejor, puntos = None, 0.0
        for p in self.pages:
            score = sum(self.weight.get(w, 0.0) for w in words & self.words[p])
            if score > puntos + 1e-9:
                mejor, puntos = p, score
        return mejor


def _split(node: _Element, page: int, pages: _Pages, state: dict) -> _Element | None:
    """Copia de `node` con solo lo que corresponde a `page`. state["last"] es la página del
    bloque anterior: un bloque que no se parece a ninguna va con el que le precede."""
    kept: list[Any] = []
    pending_headings: list[_Element] = []
    for child in node.children:
        if not isinstance(child, _Element):
            if kept and not (getattr(child, "text", "") or "").strip():
                kept.append(child)
            continue
        own = _marks(child)
        if own:
            state["last"] = min(own)
            if page in own:
                kept.extend(pending_headings)
                kept.append(child)
            pending_headings = []
            continue
        if child.tag in _HEADINGS:
            pending_headings.append(child)  # se queda con el bloque que le sigue
            continue
        if child.tag in _LISTS or child.tag in _WRAPPERS:
            inner = _split(child, page, pages, state)
            if inner is not None:
                kept.extend(pending_headings)
                kept.append(inner)
            pending_headings = []
            continue
        target = pages.best(_text(child)) or state["last"]
        state["last"] = target
        if target == page:
            kept.extend(pending_headings)
            kept.append(child)
        pending_headings = []
    if not any(isinstance(k, _Element) for k in kept):
        return None
    copy = _Element(tag=node.tag, attrs=list(node.attrs), void=node.void,
                    self_closed=node.self_closed)
    copy.children = kept
    return copy


def page_fragment(html: str, page: int, page_texts: Mapping[int, str] | None = None) -> str:
    """Lo del HTML que corresponde a la página `page` (contando desde 1).

    Una sección marcada con varias páginas (el conversor suele agrupar por temas: "2-11")
    se reparte: cada bloque va a su página por su propia marca (data-diapositiva) o, si no
    la tiene, por el parecido de su texto con el de cada página del PDF (`page_texts`).
    Se conserva el título de la sección. Sin textos del PDF, la sección va entera."""
    parts: list[str] = []

    def walk(node: _Element) -> None:
        for child in node.children:
            if not isinstance(child, _Element):
                continue
            pages_here = parse_pages(child.attr(PAGES_ATTR))
            if page in pages_here:
                part = _one_page(child, page, sorted(pages_here), page_texts)
                if part is not None:
                    parts.append(_serialize(part))
                continue
            walk(child)

    walk(_parse(html))
    return "\n".join(p for p in parts if p)


def _one_page(section: _Element, page: int, pages: list[int],
              page_texts: Mapping[int, str] | None) -> _Element | None:
    if len(pages) == 1:
        return section
    paginas = _Pages(pages, page_texts or {})
    # Marcas finas: el conversor indica la página de cada bloque, no solo de las figuras.
    has_fine_marks = any(_marks(n) for n in _iter(section) if n.tag != "figure")
    if not paginas.usable and not has_fine_marks:
        return section  # PDF sin texto y sin marcas finas: no se puede repartir
    # El título del capítulo (primer encabezado) se mantiene en todas sus diapositivas.
    title = next((c for c in section.children if isinstance(c, _Element)), None)
    title = title if title is not None and title.tag in _HEADINGS else None
    body = _Element(tag=section.tag, attrs=list(section.attrs))
    body.children = [c for c in section.children if c is not title]
    part = _split(body, page, paginas, {"last": pages[0]})
    if part is None:
        return None  # nada de esta página en la sección
    result = _Element(tag=section.tag, attrs=list(section.attrs))
    result.children = ([title, _Text(raw="\n", text="\n")] if title is not None else []) + part.children
    return result


def _visual_elements(elements: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    visuals = [
        e for e in elements
        if str(e.get("type") or "") in {"image", "drawing"} and e.get("element_id")
        and e.get("bbox_norm") and len(e["bbox_norm"]) == 4
    ]
    # Orden de lectura, como numera el conversor: de arriba abajo y de izquierda a derecha.
    return sorted(visuals, key=lambda e: (round(float(e["bbox_norm"][1]), 2), float(e["bbox_norm"][0])))


def _figure_hints(root: _Element, elements: Sequence[Mapping[str, Any]], page: int) -> None:
    """Cada <figure data-figura="k"> se asocia al k-ésimo elemento visual detectado."""
    visuals = _visual_elements(elements)
    for node in _iter(root):
        if node.tag != "figure":
            continue
        own_page = parse_pages(node.attr(FIGURE_PAGE_ATTR))
        if own_page and page not in own_page:
            continue
        order = sorted(parse_pages(node.attr(FIGURE_ORDER_ATTR)))
        if not order or not 0 < order[0] <= len(visuals):
            continue
        node.attrs = [(k, v) for k, v in node.attrs if k != ELEMENT_ID_ATTR]
        node.attrs.append((ELEMENT_ID_ATTR, str(visuals[order[0] - 1]["element_id"])))


def _iter(node: _Element):
    for child in node.children:
        if isinstance(child, _Element):
            yield child
            yield from _iter(child)


def _fix_loose_visuals(root: _Element) -> None:
    """El conversor escribe como tabla los datos de un gráfico o las clases de un diagrama,
    y a veces parte un diagrama en varias figuras. Ese texto no está en el PDF, así que su
    caja sale de textos cercanos (el título, media diapositiva) y confundiría el apuntado.
    Una tabla o figura con caja aproximada toma la de la figura bien situada que la
    contiene, porque es parte de ella; si no hay ninguna, se queda sin caja."""
    def walk(node: _Element, figure_box: list | None) -> None:
        for child in node.children:
            if not isinstance(child, _Element):
                continue
            if child.tag in {"table", "figure"} and child.attr(BBOX_SOURCE_ATTR) in _LOOSE_SOURCES:
                for item in [child, *_iter(child)]:
                    item.attrs = [(k, v) for k, v in item.attrs if k not in _MANAGED]
                if figure_box:
                    child.attrs.extend(figure_box)
            if child.tag == "figure" and child.attr(BBOX_SOURCE_ATTR) not in (None, *_LOOSE_SOURCES):
                box = [(k, v) for k, v in child.attrs if k in _MANAGED and k != ELEMENT_ID_ATTR]
                box = [(k, "inherited" if k == BBOX_SOURCE_ATTR else v) for k, v in box]
                walk(child, box)
            else:
                walk(child, figure_box)
    walk(root, None)


def slide_html(
    html: str,
    page: int,
    elements: Sequence[Mapping[str, Any]] | None,
    *,
    page_width: float = 0.0,
    page_height: float = 0.0,
    page_texts: Mapping[int, str] | None = None,
) -> str:
    """Trozo de la diapositiva `page` con sus cajas. Vacío si el HTML no la cubre."""
    fragment = page_fragment(html, page, page_texts)
    if not fragment.strip() or not elements:
        return fragment
    root = _parse(fragment)
    _figure_hints(root, elements, page)
    annotated = annotate_html_with_bboxes(
        "".join(_serialize(child) for child in root.children), elements,
        page_width=page_width, page_height=page_height,
    )
    root = _parse(annotated)
    _fix_loose_visuals(root)
    return "".join(_serialize(child) for child in root.children)


def content_version(html: str) -> str:
    """Identifica una versión del HTML del conversor (cambia si el profesor lo edita)."""
    import hashlib
    return hashlib.sha256((html or "").encode("utf-8")).hexdigest()[:12]


__all__ = ["content_version", "has_page_marks", "page_fragment", "parse_pages", "slide_html"]
