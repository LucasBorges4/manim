"""Renderiza /trabalho/cena.py e audita o layout ao fim de cada animação.

Uso: executar.py <qualidade l|m|h> <nome-da-saída> [classe]
Produz /trabalho/<saída>.mp4, <saída>.json e <saída>.png (mosaico de quadros).
"""
import importlib.util
import inspect
import json
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

import manim
from manim import Scene, config

QUALIDADE = {"l": "low_quality", "m": "medium_quality", "h": "high_quality"}
TRAB = Path("/trabalho")
TEXTOS = (manim.Text, manim.MarkupText, manim.SingleStringMathTex, manim.DecimalNumber)
problemas = {}
maior = [0, None]  # composição mais cheia da cena, sem a faixa do título


def _textos(mob):
    """Textos visíveis do mobject; fórmulas contam como uma peça só."""
    if isinstance(mob, TEXTOS) or isinstance(mob, manim.MathTex):
        pontas = mob.family_members_with_points()
        if pontas and max(max(p.get_fill_opacity(), p.get_stroke_opacity()) for p in pontas) > 0.15:
            yield mob
        return
    for s in mob.submobjects:
        yield from _textos(s)


def _rotulo(m):
    for a in ("original_text", "text", "tex_string"):
        v = getattr(m, a, None)
        if isinstance(v, str) and v:
            return v[:50]
    return type(m).__name__


def _caixa(m):
    e, d = m.get_left()[0], m.get_right()[0]
    b, t = m.get_bottom()[1], m.get_top()[1]
    return e, d, b, t


def auditar(cena):
    if isinstance(cena, manim.ThreeDScene):
        return
    quadro = getattr(cena.camera, "frame", None)
    if quadro is not None:
        cx, cy = quadro.get_center()[:2]
        mw, mh = quadro.width / 2, quadro.height / 2
    else:
        cx = cy = 0
        mw, mh = config.frame_width / 2, config.frame_height / 2
    agora = round(cena.renderer.time, 1)
    caixas = [_caixa(m) for m in cena.mobjects if m.family_members_with_points() and m.get_bottom()[1] < cy + 2.6]
    if caixas:
        e, d, b, t = (f(c) for f, c in zip((min, max, min, max), zip(*caixas)))
        if (d - e) * (t - b) > maior[0]:
            maior[:] = [(d - e) * (t - b), (e - cx, d - cx, b - cy, t - cy)]
    vistos, itens = set(), []
    for m in cena.mobjects:
        for t in _textos(m):
            if id(t) not in vistos:
                vistos.add(id(t))
                itens.append((_rotulo(t), _caixa(t)))
    for nome, (e, d, b, t) in itens:
        fora = max(cx - mw - e, d - cx - mw, cy - mh - b, t - cy - mh)
        if fora > 0.02:
            problemas.setdefault(("fora", nome), {"tipo": "fora_do_quadro", "texto": nome,
                                 "excesso": round(float(fora), 2), "instante": agora})
    # Formas preenchidas cortadas pela borda (retas, eixos e curvas podem sair).
    for m in cena.mobjects:
        for f in m.get_family():
            if (isinstance(f, (manim.Polygram, manim.Circle)) and f.get_fill_opacity() > 0.05
                    and len(f.points)):
                e, d, b, t = _caixa(f)
                fora = max(cx - mw - e, d - cx - mw, cy - mh - b, t - cy - mh)
                # fundos propositais cobrem o quadro inteiro
                fundo = d - e >= 2 * mw and t - b >= 2 * mh
                if fora > 0.1 and not fundo:
                    nome = type(f).__name__
                    problemas.setdefault(("forma", nome, round(e), round(b)), {
                        "tipo": "forma_cortada", "forma": nome,
                        "excesso": round(float(fora), 2), "instante": agora})
    auditar_linhas(cena, agora)
    for i, (n1, a) in enumerate(itens):
        for n2, c in itens[i + 1:]:
            larg = min(a[1], c[1]) - max(a[0], c[0])
            alt = min(a[3], c[3]) - max(a[2], c[2])
            if larg <= 0 or alt <= 0:
                continue
            menor = min((a[1]-a[0])*(a[3]-a[2]), (c[1]-c[0])*(c[3]-c[2]))
            if menor > 0 and larg * alt / menor > 0.12:
                problemas.setdefault(("sobre", n1, n2), {"tipo": "sobreposição",
                                     "textos": [n1, n2], "instante": agora})


def auditar_linhas(cena, agora):
    """Reta, eixo ou curva passando por dentro de um texto de outro objeto."""
    grupos = [(list(_textos(m)), [f for f in m.get_family() if isinstance(f, (manim.Line, manim.ParametricFunction))
               and len(f.points) and f.get_stroke_opacity() > 0.4 and f.get_stroke_width() > 1]
               if not isinstance(m, manim.NumberPlane) else []) for m in cena.mobjects]
    for i, (textos, _) in enumerate(grupos):
        for t in textos:
            e, d, b, c = _caixa(t)
            mx, my = (d - e) * 0.1, (c - b) * 0.2
            for j, (_, linhas) in enumerate(grupos):
                if i == j:
                    continue  # números do eixo, termos do próprio desenho
                for ln in linhas:
                    le, ld, lb, lc = _caixa(ln)
                    if le > d or ld < e or lb > c or lc < b:
                        continue
                    pts = [ln.point_from_proportion(k / 150) for k in range(151)]
                    if any(e + mx < p[0] < d - mx and b + my < p[1] < c - my for p in pts):
                        problemas.setdefault(("linha", _rotulo(t)), {"tipo": "linha_sobre_texto", "texto": _rotulo(t),
                                             "linha": type(ln).__name__, "instante": agora})


def auditar_composicao():
    """Desenho pequeno ou encostado num lado o tempo todo."""
    if not maior[1]:
        return
    e, d, b, t = maior[1]
    if abs(e + d) / 2 > 1.5:
        lado = "direita" if e + d < 0 else "esquerda"
        problemas["lado"] = {"tipo": "tela_vazia", "detalhe": f"a metade {lado} fica vazia a cena toda; centralize ou ocupe-a"}
    if d - e < 6 and t - b < 3.5:
        problemas["pequeno"] = {"tipo": "desenho_pequeno", "detalhe": f"ocupa só {d - e:.1f} x {t - b:.1f} do quadro; amplie"}


def main():
    qualidade, saida = sys.argv[1], sys.argv[2]
    pedida = sys.argv[3] if len(sys.argv) > 3 else None
    rel = {"ok": False}
    try:
        original = Scene.play

        def play(self, *a, **k):
            r = original(self, *a, **k)
            auditar(self)
            return r
        Scene.play = play

        midia = tempfile.mkdtemp()
        config.update({"quality": QUALIDADE[qualidade], "media_dir": midia,
                       "disable_caching": True, "progress_bar": "none",
                       "verbosity": "ERROR"})
        spec = importlib.util.spec_from_file_location("cena", TRAB / "cena.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        classes = [c for _, c in inspect.getmembers(mod, inspect.isclass)
                   if issubclass(c, Scene) and c.__module__ == "cena"]
        if pedida:
            classes = [c for c in classes if c.__name__ == pedida]
        if not classes:
            raise ValueError("Nenhuma classe Scene encontrada no código.")
        cena = classes[-1]()
        cena.render()
        origem = Path(cena.renderer.file_writer.movie_file_path)
        if not origem.exists():
            raise ValueError("A cena não tem nenhuma animação (nenhum play ou wait).")
        shutil.copyfile(origem, TRAB / f"{saida}.mp4")
        dur = float(cena.renderer.time)
        auditar_composicao()
        import fabrica_cena
        # Seis quadros, de 15% a ~98% da cena: o último mostra o estado final.
        passo = dur / 6
        quadros = f"isnan(prev_selected_t)*gte(t,{dur * 0.15:.3f})+gte(t-prev_selected_t,{max(passo - 0.07, 0):.3f})"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(origem), "-vf",
                        f"select='{quadros}',scale=640:-2,tile=2x3:padding=6",
                        "-frames:v", "1", str(TRAB / f"{saida}.png")], check=False)
        for nome, f in (("meio", 0.5), ("fim", 0.98)):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur * f:.2f}", "-i", str(origem), "-frames:v", "1",
                            "-q:v", "3", str(TRAB / f"{saida}_{nome}.jpg")], check=False)
        rel = {"ok": True, "duracao": round(dur, 2), "problemas": list(problemas.values())[:12],
               "atrasos": fabrica_cena.ATRASOS[:8]}
    except BaseException as e:  # inclui SystemExit vindo do código gerado
        tb = traceback.extract_tb(e.__traceback__)
        linhas = [f"linha {f.lineno}: {f.line}" for f in tb if f.filename.endswith("cena.py")]
        rel = {"ok": False, "erro": f"{type(e).__name__}: {e}"[:1800], "onde": linhas[-3:]}
    (TRAB / f"{saida}.json").write_text(json.dumps(rel, ensure_ascii=False))


main()
