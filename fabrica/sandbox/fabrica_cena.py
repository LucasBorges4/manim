"""Classe base das cenas da fábrica: sincroniza a animação com a narração.

`self.fala(i)` espera até o instante em que a fala `i` começa no áudio. Se a
animação já passou desse ponto, nada é feito e o atraso vai para o relatório.
"""
import json
from pathlib import Path

from manim import Scene

_ARQ = Path("/trabalho/falas.json")
FALAS = json.loads(_ARQ.read_text()) if _ARQ.exists() else []
ATRASOS = []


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
