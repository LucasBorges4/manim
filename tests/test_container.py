"""Testes com a imagem real (pulados se ela não existir)."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from fabrica import config, pipeline, render

TEM = subprocess.run(["docker", "image", "inspect", config.IMAGEM], capture_output=True).returncode == 0
CENA = "from manim import *\nclass Cena(Scene):\n    def construct(self):\n        "


@unittest.skipUnless(TEM, "imagem não construída: python -m fabrica preparar")
class Container(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.p = Path(t.name)

    def test_isolado(self):
        r = render.renderizar(self.p, "import urllib.request\nurllib.request.urlopen('http://1.1.1.1', timeout=3)")
        self.assertIn("unreachable", r["erro"])
        r = render.renderizar(self.p, "open('/fabrica/x','w')")
        self.assertFalse(r["ok"])

    def test_auditoria_de_layout(self):
        r = render.renderizar(self.p, CENA + "self.add(Text('um'), Text('dois').shift(RIGHT*0.2), Text('fora').shift(RIGHT*7),"
                              " Square(3, fill_opacity=1).shift(UP*3)); self.wait(1)")
        tipos = {p["tipo"] for p in r["problemas"]} - {"tela_vazia", "desenho_pequeno"}
        self.assertEqual(tipos, {"sobreposição", "fora_do_quadro", "forma_cortada"}, r)

    def test_composicao(self):
        def tipos(corpo):
            return {p["tipo"] for p in render.renderizar(self.p, CENA + corpo)["problemas"]}
        self.assertEqual(tipos("self.add(Circle(1).shift(LEFT*4)); self.wait(0.2)"), {"tela_vazia", "desenho_pequeno"})
        self.assertEqual(tipos("self.add(Circle(2.2), Text('T').to_edge(UP)); self.wait(0.2)"), set())

    def test_linha_sobre_texto_e_ajudantes(self):
        r = render.renderizar(self.p, "from fabrica_cena import reta, quadrado_externo\n" + CENA +
            "a = Axes([-1, 3], [-1, 5]); t = reta(a, 1, 1, 2, [0.5, 2])\n"
            "        assert np.allclose(t.get_start(), a.c2p(0.5, 0)) and np.allclose(t.get_end(), a.c2p(2, 3))\n"
            "        q = quadrado_externo(ORIGIN, RIGHT, UP); assert np.allclose(q.get_center(), [0.5, -0.5, 0])\n"
            "        self.add(a, t, MathTex('abc').move_to(a.c2p(1, 1)), Text('livre').shift(LEFT*5+UP*2)); self.wait(0.2)")
        self.assertTrue(r["ok"], r)
        self.assertEqual([(p["tipo"], p["texto"]) for p in r["problemas"]], [("linha_sobre_texto", "abc")])

    def test_narracao_reserva_e_montagem(self):
        d = self.p / "cenas" / "1"
        cena = {"n": 1, "dados": {"titulo": "Título com ç", "falas": [
            {"texto": "Olá, esta é a primeira fala.", "na_tela": "Primeira", "formula": r"\frac{1}{2}"},
            {"texto": "E esta é a segunda.", "na_tela": "Segunda", "formula": r"\frac{"}]}}
        pipeline.narrar(d, cena)
        r = render.renderizar(d, pipeline.codigo_reserva(cena), "l", "final")
        self.assertTrue(r["ok"], r)
        # duas linhas curtas de texto são mesmo um desenho pequeno; nada além disso
        self.assertEqual(({p["tipo"] for p in r["problemas"]} - {"desenho_pequeno"}, r["atrasos"]), (set(), []))
        fim = json.loads((d / "falas.json").read_text())[-1]["fim"]
        self.assertAlmostEqual(r["duracao"], fim, delta=0.3)
        cod, log = render.rodar(self.p, "python", "/fabrica/montar.py", "l")
        self.assertEqual(cod, 0, log)
        self.assertIn("segunda", (self.p / "video.vtt").read_text())


if __name__ == "__main__":
    unittest.main()
