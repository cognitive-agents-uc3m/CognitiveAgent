"""Señalar a distancia: la línea del brazo elige una caja de la diapositiva (slide-boxes.js)."""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "cognitive_agent" / "adapters" / "inbound" / "web"
PLANAR = ROOT / "modulo_gestos" / "src" / "modules" / "homografia" / "planar.js"

PREAMBULO = """
import fs from 'node:fs';
const cargar = r => import('data:text/javascript;base64,' + fs.readFileSync(r).toString('base64'));
const m = await cargar(%s);
const { PlanarHomography } = await cargar(%s);
const caja = (x0, y0, x1, y1) => ({ x0, y0, x1, y1 });
const linea = (x0, y0, x1, y1) => ({ desde: { x: x0, y: y0 }, hasta: { x: x1, y: y1 } });
const titulo = caja(.1, .1, .4, .2), tabla = caja(.5, .25, .9, .75);
"""


@unittest.skipUnless(shutil.which("node"), "requiere Node.js")
class SlideBoxesTests(unittest.TestCase):
    def js(self, expresion: str, previo: str = ""):
        guion = (PREAMBULO % (json.dumps(str(WEB / "slide-boxes.js")), json.dumps(str(PLANAR)))
                 + previo + f"\nconsole.log(JSON.stringify({expresion}));")
        r = subprocess.run(["node", "--input-type=module", "-"], input=guion, capture_output=True,
                           encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_prefers_the_box_crossed_near_its_centre(self):
        # Roza el título por abajo y cruza la tabla casi por el medio.
        self.assertEqual(self.js("m.elegirCaja([titulo, tabla], linea(0, .16, 1, .56))"),
                         {"x0": .5, "y0": .25, "x1": .9, "y1": .75})

    def test_tie_goes_to_the_box_closest_to_the_hand(self):
        cajas = "const a = caja(.1, .4, .3, .6), b = caja(.6, .4, .8, .6);"
        self.assertEqual(self.js("m.elegirCaja([b, a], linea(0, .5, 1, .5)).x0", cajas), .1)
        self.assertEqual(self.js("m.elegirCaja([a, b], linea(1, .5, 0, .5)).x0", cajas), .6)

    def test_no_box_crossed(self):
        self.assertIsNone(self.js("m.elegirCaja([titulo, tabla], linea(0, .95, 1, .95))"))

    def test_point_avoids_a_smaller_box_in_the_centre(self):
        # El servidor toma la caja más pequeña que contiene el punto.
        p = self.js("m.puntoEnCaja(tabla, [tabla, caja(.65, .45, .75, .55)])")
        self.assertTrue(.5 <= p["x"] <= .9 and .25 <= p["y"] <= .75)
        self.assertFalse(.65 <= p["x"] <= .75 and .45 <= p["y"] <= .55)

    def test_selection_ignores_tremor_but_follows_a_real_change(self):
        previo = """
        const s = new m.SelectorDeCaja(), cs = [titulo, tabla], x = [];
        const aT = linea(0, .15, 1, .15), aB = linea(0, .5, 1, .5);
        for (const [t, l] of [[0, aB], [50, aT], [200, aB], [300, aT], [650, aT], [700, null], [1100, null], [1250, null]])
          x.push(s.actualizar(cs, l, t)?.x0 ?? null);
        """
        self.assertEqual(self.js("x", previo), [.5, .5, .5, .5, .1, .1, .1, None])

    def test_ray_is_mapped_through_the_calibration_and_back(self):
        previo = """
        const e = [{x:200,y:100},{x:600,y:140},{x:580,y:420},{x:210,y:380}];
        const h = new PlanarHomography(); h.compute(e, 1, 1);
        const t = m.tramoEnDiapositiva({x:50,y:250}, {x:1,y:0}, e, h);
        const dentro = m.tramoEnDiapositiva({x:400,y:250}, {x:1,y:0}, e, h);
        const fuera = m.tramoEnDiapositiva({x:50,y:250}, {x:-1,y:0}, e, h);
        const q = h.transformPoint(400, 250), v = m.aCamara(h, q);
        """
        entra, sale, d, fuera, v = self.js(
            "[t.desde, t.hasta, dentro.desde, fuera, v]", previo)
        self.assertAlmostEqual(entra["x"], 0, places=6)
        self.assertAlmostEqual(sale["x"], 1, places=6)
        self.assertTrue(0 < d["x"] < 1)   # con la mano sobre la diapositiva, empieza en la mano
        self.assertIsNone(fuera)
        self.assertAlmostEqual(v["x"], 400, places=4)
        self.assertAlmostEqual(v["y"], 250, places=4)


if __name__ == "__main__":
    unittest.main()
