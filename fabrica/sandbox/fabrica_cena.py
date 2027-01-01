"""Classe base das cenas da fábrica: sincroniza a animação com a narração.

`self.fala(i)` espera até o instante em que a fala `i` começa no áudio. Se a
animação já passou desse ponto, nada é feito e o atraso vai para o relatório.
"""
import json
from pathlib import Path

import numpy as np
from manim import Polygon, Scene

_ARQ = Path("/trabalho/falas.json")
FALAS = json.loads(_ARQ.read_text()) if _ARQ.exists() else []
ATRASOS = []


def reta(eixos, x0, y0, m, x_range, **estilo):
    """Reta de inclinação `m` que passa por (x0, y0), em coordenadas do gráfico."""
    return eixos.plot(lambda x: y0 + m * (x - x0), x_range=list(x_range), **estilo)


def quadrado_externo(p, q, r, **estilo):
    """Quadrado sobre o lado PQ, do lado oposto ao vértice R do triângulo."""
    p, q, r = (np.array(v, dtype=float) for v in (p, q, r))
    d = q - p
    n = np.array([-d[1], d[0], 0.0])
    if np.dot(n, r - p) > 0:
        n = -n
    return Polygon(p, q, q + n, p + n, **estilo)


class CenaNarrada(Scene):
    def fala(self, i):
        if not 0 <= i < len(FALAS):
            raise IndexError(f"fala({i}) não existe; há falas de 0 a {len(FALAS) - 1}")
        self._ate(FALAS[i]["inicio"], f"fala {i}")

    def _ate(self, instante, nome):
        falta = instante - self.renderer.time
        if falta > 0.05:
            self.wait(falta)
        elif falta < -1.0:
            ATRASOS.append({"ponto": nome, "atraso": round(-falta, 1)})

    def tear_down(self):
        if FALAS:
            self._ate(FALAS[-1]["fim"], "fim da narração")
        super().tear_down()
