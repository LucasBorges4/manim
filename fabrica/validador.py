"""Checagem estática do código gerado: barata, evita gastar um render à toa.

NÃO é a barreira de segurança; quem isola o código é o container (render.py).
"""
import ast
import re

IMPORTS = {"manim", "numpy", "math", "random", "itertools", "functools", "collections", "fabrica_cena"}
PROIBIDOS = {"open", "exec", "eval", "compile", "__import__", "input", "breakpoint", "globals", "vars"}
SEM_ARQUIVO = {"ImageMobject", "SVGMobject", "add_sound"}


def validar(codigo, n_falas=None):
    """Lista de problemas; vazia significa que pode renderizar."""
    try:
        arv = ast.parse(codigo)
    except SyntaxError as e:
        return [f"Erro de sintaxe na linha {e.lineno}: {e.msg}: {(e.text or '').strip()}"]
    erros = []
    cena = next((n for n in arv.body if isinstance(n, ast.ClassDef) and n.name == "Cena"), None)
    if not cena:
        erros.append("Falta a classe `Cena(CenaNarrada)`.")
    elif "CenaNarrada" not in [getattr(b, "id", getattr(b, "attr", "")) for b in cena.bases]:
        erros.append("A classe Cena deve herdar de CenaNarrada (from fabrica_cena import CenaNarrada).")
    falas = set()
    for n in ast.walk(arv):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            nomes = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
            for m in nomes:
                if m.split(".")[0] not in IMPORTS:
                    erros.append(f"Linha {n.lineno}: import de '{m}' não permitido.")
        elif isinstance(n, ast.Call):
            nome = getattr(n.func, "id", getattr(n.func, "attr", ""))
            if isinstance(n.func, ast.Name) and nome in PROIBIDOS:
                erros.append(f"Linha {n.lineno}: '{nome}' não permitido.")
            if nome in SEM_ARQUIVO:
                erros.append(f"Linha {n.lineno}: '{nome}' depende de arquivo externo, que não existe aqui.")
            if nome == "fala" and n.args and isinstance(n.args[0], ast.Constant):
                falas.add(n.args[0].value)
            if nome in ("MathTex", "Tex"):
                for a in n.args:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        fora = re.sub(r"\\(text|mathrm|textbf)\{[^}]*\}", "", a.value)
                        if nome == "MathTex" and re.search(r"[À-ÿ]", fora):
                            erros.append(f"Linha {n.lineno}: acento em MathTex só dentro de \\text{{...}}.")
                        if re.search(r"[\t\f\x08\r]", a.value):
                            erros.append(f"Linha {n.lineno}: LaTeX sem r'...': a barra virou caractere de controle.")
    # `for i in range(n): self.fala(i)` é legítimo, então só cobra quem usa constantes.
    if n_falas and "fala(" not in codigo:
        erros.append("Use self.fala(i) antes dos blocos de animação para sincronizar com a narração.")
    elif n_falas and falas and len(falas) < n_falas and not re.search(r"fala\([a-z]", codigo):
        faltam = sorted(set(range(n_falas)) - falas)
        erros.append(f"Faltam as chamadas self.fala(i) para i em {faltam}.")
    return erros
