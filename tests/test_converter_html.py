"""Enlace con el conversor PDF→HTML accesible (accesibilidad_pdf)."""
from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cognitive_agent.adapters.outbound.documents.converter_source import (
    ConverterAwareDescriptionGenerator,
    GcsConverterStore,
    is_converter_description,
)
from cognitive_agent.domain.services import converter_html
from cognitive_agent.domain.services.slide_html_bboxes import bboxes_in_html
from cognitive_agent.domain.value_objects.identifiers import DeckId, SlideIdentifier
from cognitive_agent.domain.value_objects.slide_description import (
    DescriptionStatus,
    SlideDescription,
)
from cognitive_agent.domain.value_objects.subject import Subject

HTML = """<main><h1>Tema</h1>
<section aria-labelledby="a" data-diapositivas="1"><h2 id="a">Introducción</h2><p>Objetivos del tema</p></section>
<section aria-labelledby="b" data-diapositivas="2-3"><h2 id="b">Jerarquía de memoria</h2>
  <p>Una sola caché no puede maximizar rapidez y capacidad</p>
  <figure data-diapositiva="3" data-figura="1"><figcaption>Diagrama de la jerarquía</figcaption></figure>
  <table><caption>Datos del gráfico</caption><tr><td>16 KB</td><td>5 %</td></tr></table>
</section>
<section aria-labelledby="c" data-diapositivas="1,4"><h2 id="c">Resumen</h2><p>Conclusiones finales</p></section>
</main>"""

ELEMENTOS = [
    {"element_id": "t1", "type": "text", "role": "title", "bbox_norm": (0.05, 0.05, 0.6, 0.15),
     "text": "Jerarquía de memoria"},
    {"element_id": "t2", "type": "text", "role": "body_text", "bbox_norm": (0.05, 0.3, 0.5, 0.4),
     "text": "Una sola caché no puede maximizar rapidez y capacidad"},
    {"element_id": "v1", "type": "drawing", "role": "diagram", "bbox_norm": (0.6, 0.25, 0.95, 0.9)},
]


class FragmentTests(unittest.TestCase):
    def test_pages(self):
        self.assertEqual(converter_html.parse_pages("4"), {4})
        self.assertEqual(converter_html.parse_pages("4-6"), {4, 5, 6})
        self.assertEqual(converter_html.parse_pages("1, 4"), {1, 4})
        self.assertEqual(converter_html.parse_pages("x"), set())

    def test_each_slide_gets_its_sections(self):
        uno = converter_html.page_fragment(HTML, 1)
        self.assertIn("Introducción", uno)
        self.assertIn("Resumen", uno)
        self.assertNotIn("Jerarquía", uno)
        self.assertIn("Jerarquía", converter_html.page_fragment(HTML, 2))
        self.assertIn("Jerarquía", converter_html.page_fragment(HTML, 3))
        self.assertEqual(converter_html.page_fragment(HTML, 9).strip(), "")

    def test_boxes_for_text_and_figure_but_not_for_loose_tables(self):
        cajas = {b["tag"]: b for b in bboxes_in_html(converter_html.slide_html(HTML, 3, ELEMENTOS))}
        self.assertEqual(cajas["figure"]["bbox_norm"], (0.6, 0.25, 0.95, 0.9))
        self.assertEqual(cajas["figure"]["source"], "model-id")
        self.assertEqual(cajas["p"]["bbox_norm"], (0.05, 0.3, 0.5, 0.4))
        self.assertNotIn("table", cajas)  # su texto no está en el PDF: sin caja
        # El texto visible no cambia: la tabla sigue en la descripción.
        self.assertIn("Datos del gráfico", converter_html.slide_html(HTML, 3, ELEMENTOS))

    def test_without_elements_the_fragment_is_used_as_is(self):
        self.assertEqual(converter_html.slide_html(HTML, 2, []), converter_html.page_fragment(HTML, 2))


class FakeStore:
    def __init__(self, html, sha="abc"):
        self.html, self.sha = html, sha

    def html_for(self, sha):
        return self.html if sha == self.sha else None


class FakeInner:
    name = "prompted"

    def __init__(self):
        self.descritas = []

    def describe(self, *, slide, **_):
        self.descritas.append(slide.number)
        return SlideDescription(slide=slide, content="<p>propia</p>", prompt_version="slide_description_html@v2")


def diapo(n, sha="abc"):
    return SlideIdentifier(DeckId(f"{sha}:v3:perfil"), n - 1)


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.inner = FakeInner()
        self.gen = ConverterAwareDescriptionGenerator(self.inner, FakeStore(HTML))

    def describe(self, slide):
        return self.gen.describe(slide=slide, slide_count=4, subject=Subject.GENERIC,
                                 layout={"page_w": 960, "page_h": 540, "elements": ELEMENTOS})

    def test_uses_the_converter_when_it_covers_the_slide(self):
        d = self.describe(diapo(3))
        self.assertTrue(is_converter_description(d))
        self.assertIn("Jerarquía de memoria", d.content)
        self.assertEqual(d.status, DescriptionStatus.READY)
        self.assertEqual(self.inner.descritas, [])

    def test_falls_back_when_the_slide_or_the_pdf_is_not_covered(self):
        self.assertFalse(is_converter_description(self.describe(diapo(9))))
        self.assertFalse(is_converter_description(self.describe(diapo(1, sha="otro"))))
        self.assertEqual(self.inner.descritas, [9, 1])

    def test_refresh_only_when_the_converter_version_is_new(self):
        propia = SlideDescription(slide=diapo(3), content="<p>x</p>", prompt_version="slide_description_html@v2")
        self.assertTrue(self.gen.needs_refresh(diapo(3), propia))
        self.assertFalse(self.gen.needs_refresh(diapo(3), self.describe(diapo(3))))
        self.assertFalse(self.gen.needs_refresh(diapo(9), propia))  # el HTML no la cubre
        # La cubría una conversión anterior y la nueva ya no: vuelve a la propia.
        antigua = SlideDescription(slide=diapo(9), content="<p>capítulo</p>", prompt_version="accesibilidad_pdf@viejo")
        self.assertTrue(self.gen.needs_refresh(diapo(9), antigua))
        self.assertFalse(is_converter_description(self.describe(diapo(9))))
        # Sin poder leer el conversor (red), no se toca.
        sin_red = ConverterAwareDescriptionGenerator(self.inner, FakeStore(HTML, sha="nadie"))
        self.assertFalse(sin_red.needs_refresh(diapo(9), antigua))


class FakeResponse:
    def __init__(self, status, body=b""):
        self.status_code, self.content = status, body

    def json(self):
        import json
        return json.loads(self.content)


class FakeSession:
    def __init__(self, files):
        self.files, self.urls = files, []

    def get(self, url, params=None, timeout=None):
        from urllib.parse import unquote
        self.urls.append(url)
        name = unquote(url.split("/o/", 1)[1])
        return FakeResponse(200, self.files[name]) if name in self.files else FakeResponse(404)


class GcsStoreTests(unittest.TestCase):
    def test_reads_the_pointer_and_the_html(self):
        sesion = FakeSession({"por_pdf/abc.json": b'{"asignatura": "AC", "id": "x1"}',
                              "html/AC/x1.html": HTML.encode("utf-8")})
        store = GcsConverterStore("cubo", session=sesion)
        self.assertEqual(store.html_for("abc"), HTML)
        self.assertEqual(store.html_for("abc"), HTML)
        self.assertEqual(len(sesion.urls), 2)  # la segunda vez, de la caché
        self.assertIsNone(store.html_for("otro"))

    def test_ignores_old_conversions_without_page_marks(self):
        sesion = FakeSession({"por_pdf/abc.json": b'{"asignatura": "AC", "id": "x1"}',
                              "html/AC/x1.html": b"<main><section><h2>Sin marcas</h2></section></main>"})
        self.assertIsNone(GcsConverterStore("cubo", session=sesion).html_for("abc"))

    def test_errors_do_not_break_the_class(self):
        class Rota:
            def get(self, *a, **k):
                raise OSError("sin red")
        self.assertIsNone(GcsConverterStore("cubo", session=Rota()).html_for("abc"))


class PrecomputeRefreshTests(unittest.TestCase):
    """Al subir un PDF ya descrito, las diapositivas que cubre el conversor se rehacen."""

    def test_existing_descriptions_are_replaced_by_the_converter(self):
        import fitz
        from cognitive_agent.infrastructure.config.settings import load_settings
        from cognitive_agent.infrastructure.dependency_injection.container import build_container
        carpeta = Path(tempfile.mkdtemp())
        pdf = carpeta / "tema.pdf"
        doc = fitz.open()
        textos = ["Objetivos del tema", "Jerarquía de memoria. Una sola caché no puede maximizar rapidez y capacidad",
                  "Diagrama de la jerarquía", "Conclusiones finales"]
        for texto in textos:
            doc.new_page().insert_text((72, 72), texto)
        doc.save(pdf)
        settings = load_settings(root=Path(__file__).resolve().parents[1], overrides={
            "persistence": {"backend": "memory"},
            "llm": {"provider": "fake", "detection_provider": "fake", "clarification_provider": "fake",
                    "notes_provider": "fake", "deixis_provider": "fake"},
            "stt": {"provider": "fake"}, "deixis": {"detector": "rules"},
            "telemetry": {"enabled": False, "sink": "null"}})
        container = build_container(settings)
        try:
            pre = container.precompute
            pre.policy = type(pre.policy)(inter_slide_delay_seconds=0, cooldown_seconds=0)
            sha = container.documents.fingerprint(pdf)
            deck = f"{sha}:v3"
            for i in range(4):  # descripciones propias de una subida anterior
                container.descriptions.save(SlideDescription(
                    slide=SlideIdentifier(DeckId(deck), i), content="<p>propia</p>",
                    prompt_version="slide_description_html@v2"))
            pre.generator = ConverterAwareDescriptionGenerator(pre.generator, FakeStore(HTML, sha))
            pre.enqueue(deck_id=deck, slide_count=4, document_path=str(pdf), subject=Subject.GENERIC)
            for _ in range(200):
                origen = [is_converter_description(container.descriptions.get(SlideIdentifier(DeckId(deck), i)))
                          for i in range(4)]
                if origen == [True, True, True, True] and deck not in pre._inflight:
                    break
                time.sleep(0.05)
            self.assertEqual(origen, [True, True, True, True])
        finally:
            container.shutdown()




class SplitTests(unittest.TestCase):
    """El conversor agrupa por temas: una sección de varias páginas se reparte."""
    HTML = """<section data-diapositivas="2-4"><h2>1. Introducción</h2>
      <p>Un suceso es el resultado de un experimento aleatorio.</p>
      <h3>Espacio muestral</h3><p>El espacio muestral reúne todos los resultados posibles.</p>
      <ul><li>Unión de sucesos: ocurre A o B.</li><li>Intersección de sucesos: ocurren A y B.</li></ul>
      <figure data-diapositiva="3" data-figura="1"><figcaption>Diagrama de Venn</figcaption></figure>
    </section>"""
    TEXTOS = {2: "Suceso. Resultado de un experimento aleatorio",
              3: "Espacio muestral: todos los resultados posibles",
              4: "Unión de sucesos A o B. Intersección de sucesos A y B"}

    def test_each_page_gets_only_its_blocks_and_the_chapter_title(self):
        dos, tres, cuatro = (converter_html.page_fragment(self.HTML, n, self.TEXTOS) for n in (2, 3, 4))
        for f in (dos, tres, cuatro):
            self.assertIn("1. Introducción", f)
        self.assertIn("resultado de un experimento", dos)
        self.assertNotIn("Espacio muestral", dos)
        self.assertIn("Espacio muestral", tres)       # el subtítulo va con su párrafo
        self.assertIn("Diagrama de Venn", tres)       # la figura, por su marca
        self.assertIn("Intersección", cuatro)
        self.assertNotIn("Diagrama de Venn", cuatro)

    def test_fine_marks_win_over_text(self):
        html = self.HTML.replace("<p>Un suceso", '<p data-diapositiva="4">Un suceso')
        self.assertIn("Un suceso", converter_html.page_fragment(html, 4, self.TEXTOS))
        self.assertNotIn("Un suceso", converter_html.page_fragment(html, 2, self.TEXTOS))

    def test_without_pdf_text_the_section_goes_whole(self):
        self.assertIn("Intersección", converter_html.page_fragment(self.HTML, 2, {}))


class ProgressTests(unittest.TestCase):
    def test_not_complete_while_replacing_descriptions(self):
        from cognitive_agent.application.use_cases.precompute import PrecomputeProgress
        trabajando = PrecomputeProgress(deck_id="d", total=4, ready=4, running=True)
        self.assertFalse(trabajando.is_complete)
        self.assertIn("actualizando", trabajando.as_text())
        self.assertTrue(PrecomputeProgress(deck_id="d", total=4, ready=4).is_complete)


if __name__ == "__main__":
    unittest.main()
