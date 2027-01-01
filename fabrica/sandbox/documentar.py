"""Mostra a assinatura real de um símbolo do Manim instalado (ex.: Axes.plot)."""
import inspect
import sys

import manim

nome = sys.argv[1]
obj = manim
try:
    for parte in nome.split("."):
        if parte.startswith("_"):
            raise AttributeError
        obj = getattr(obj, parte)
except AttributeError:
    chave = nome.split(".")[-1].lower()
    base = obj if obj is not manim else manim
    perto = [n for n in dir(base) if chave[:5] in n.lower() and not n.startswith("_")][:15]
    print(f"'{nome}' NÃO existe no Manim {manim.__version__}. Parecidos: {', '.join(perto) or 'nenhum'}")
    sys.exit()
try:
    print(nome + str(inspect.signature(obj)))
except (TypeError, ValueError):
    print(nome, "=", repr(obj)[:200])
if inspect.isclass(obj):
    print("Métodos:", ", ".join(n for n, v in vars(obj).items() if callable(v) and not n.startswith("_"))[:900])
print((inspect.getdoc(obj) or "")[:1800])
