"""Linha de produção. Cada etapa grava o que fez e é pulada se já estiver pronta."""
import base64
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import banco, config, ferramentas, openrouter, render
from .validador import validar

GUIA = (Path(__file__).parent / "guias" / "manim.md").read_text(encoding="utf-8")
PALAVRAS_POR_SEGUNDO = 2.3


class Cancelado(Exception):
    pass


def _funcao(nome, descricao, **props):
    return {"type": "function", "function": {"name": nome, "description": descricao, "parameters": {
        "type": "object", "properties": props, "required": list(props)}}}


S = {"type": "string"}
LISTA = {"type": "array", "items": S}
T_ROTEIRO = _funcao("entregar_roteiro", "Entrega o roteiro completo do vídeo.", titulo=S, cenas={
    "type": "array", "items": {"type": "object", "required": ["titulo", "objetivo", "visual", "falas"], "properties": {
        "titulo": S, "objetivo": S,
        "visual": {"type": "string", "description": "O que se vê e como se move, fala a fala, com posições e valores"},
        "falas": {"type": "array", "items": {"type": "object", "required": ["texto", "na_tela", "formula"], "properties": {
            "texto": {"type": "string", "description": "O que o narrador diz, por extenso"},
            "na_tela": {"type": "string", "description": "Resumo de até 8 palavras"},
            "formula": {"type": "string", "description": "LaTeX sem cifrões, ou vazio"}}}}}}})
T_PARECER = _funcao("entregar_parecer", "Entrega o parecer técnico do roteiro.", correto={"type": "boolean"}, erros=LISTA)
T_REVISAO = _funcao("entregar_revisao", "Entrega a revisão visual da cena.",
                     conferencias={**LISTA, "description": "Cada ponto, reta, curva, medida e rótulo: onde deveria estar, onde está, confere?"},
                     aprovado={"type": "boolean"}, problemas=LISTA)
T_CENA = _funcao("renderizar_cena", "Valida e renderiza o código completo da cena; devolve erros, problemas de layout "
                 "e a opinião do revisor visual. A cena termina quando voltar aprovada.", codigo=S)


def _args(msg):
    """Argumentos da primeira ferramenta chamada; {} se o modelo mandou JSON inválido."""
    try:
        a = json.loads(msg["tool_calls"][0]["function"]["arguments"], strict=False)
        return a if isinstance(a, dict) else {}
    except (KeyError, IndexError, ValueError):
        return {}


# ---------- 1. Roteiro ----------
def problemas_do_roteiro(r, duracao):
    cenas = r.get("cenas")
    if not isinstance(r.get("titulo"), str) or not isinstance(cenas, list) or not 1 <= len(cenas) <= 12:
        return ["O roteiro precisa de título e de 1 a 12 cenas."]
    erros, palavras = [], 0
    for i, c in enumerate(cenas, 1):
        if not isinstance(c, dict) or not all(isinstance(c.get(k), str) and c[k].strip() for k in ("titulo", "objetivo", "visual")):
            erros.append(f"Cena {i}: faltam título, objetivo ou visual.")
            continue
        falas = c.get("falas")
        if not isinstance(falas, list) or not 1 <= len(falas) <= 6:
            erros.append(f"Cena {i}: use de 1 a 6 falas.")
            continue
        for j, f in enumerate(falas, 1):
            if not isinstance(f, dict) or not all(isinstance(f.get(k), str) for k in ("texto", "na_tela", "formula")) or not f["texto"].strip():
                erros.append(f"Cena {i}, fala {j}: precisa de texto, na_tela e formula (pode ser vazia).")
                continue
            n = len(f["texto"].split())
            palavras += n
            if n > 45:
                erros.append(f"Cena {i}, fala {j}: {n} palavras; o máximo é 45, divida.")
            simb = re.findall(r"[\\$^_=+*/<>√π²³°×÷≠≤≥]", f["texto"])
            if simb:
                erros.append(f"Cena {i}, fala {j}: escreva por extenso, sem os símbolos {' '.join(sorted(set(simb)))}.")
    alvo = duracao * PALAVRAS_POR_SEGUNDO
    if not erros and not 0.65 * alvo <= palavras <= 1.35 * alvo:
        erros.append(f"A narração tem {palavras} palavras; para {duracao} s precisa de cerca de {alvo:.0f}.")
    return erros


def roteirizar(v):
    n_cenas = max(1, min(10, round(v["duracao"] / 22)))
    msgs = [{"role": "system", "content":
             "Você é professor e roteirista de vídeos educativos animados em Manim, em português do Brasil. "
             "Explique com uma pergunta ou situação concreta, construa a intuição visualmente e só então formalize. "
             "Tudo precisa estar matematicamente correto: refaça as contas dos exemplos. "
             "A narração será lida por voz sintética: frases curtas, números e símbolos por extenso "
             "('x ao quadrado', 'três vezes dois é igual a seis'), nada de LaTeX na fala. "
             "Em 'visual', descreva algo que dê para desenhar com formas, gráficos e fórmulas (sem fotos nem personagens), "
             "com poucos elementos por vez. Cada cena é independente e começa com a tela vazia."},
            {"role": "user", "content": f"Tema: {v['tema']}\nPúblico: {v['publico']}\nDuração: {v['duracao']} s, "
             f"ou seja, cerca de {v['duracao'] * PALAVRAS_POR_SEGUNDO:.0f} palavras de narração no total, em {n_cenas} cena(s) de 2 a 4 falas."}]
    roteiro, pareceres, avisos = None, 0, []
    for _ in range(7):
        msg, modelo = openrouter.conversar("roteiro", msgs, [T_ROTEIRO], v["id"], "entregar_roteiro")
        r = _args(msg)
        erros = problemas_do_roteiro(r, v["duracao"])
        if not erros:
            roteiro, avisos = r, []
            if pareceres == 2:
                avisos = ["O roteiro foi corrigido, mas a última versão não passou por novo parecer."]
                break
            pareceres += 1
            p, revisor = openrouter.conversar("parecer", [{"role": "user", "content":
                "Confira este roteiro de vídeo educativo. Refaça cada conta e cheque cada afirmação. Aponte SOMENTE erros "
                "de conteúdo (matemática ou fato errado, ou visual que contradiz a fala), não gosto ou estilo.\n"
                + json.dumps(r, ensure_ascii=False)}], [T_PARECER], v["id"], "entregar_parecer")
            a = _args(p)
            erros = [str(e) for e in a.get("erros") or []] if a.get("correto") is not True else []
            banco.evento(v["id"], f"Roteiro de {modelo}; parecer de {revisor}: " + ("aprovado" if not erros else f"{len(erros)} erro(s)"))
            if not erros:
                break
            avisos = ["O parecer apontou no roteiro: " + "; ".join(erros)[:600]]
        msgs += [msg, {"role": "tool", "tool_call_id": msg["tool_calls"][0]["id"],
                       "content": "Corrija e entregue o roteiro completo de novo:\n- " + "\n- ".join(erros[:12])}]
    if not roteiro:
        raise RuntimeError("Os modelos não produziram um roteiro válido: " + "; ".join(erros)[:400])
    roteiro["avisos"] = avisos
    with banco.conexao() as c:  # roteiro e cenas entram juntos ou não entram
        c.execute("DELETE FROM cenas WHERE video=?", (v["id"],))
        c.executemany("INSERT INTO cenas(video,n,dados) VALUES(?,?,?)",
                      [(v["id"], i, json.dumps(x, ensure_ascii=False)) for i, x in enumerate(roteiro["cenas"], 1)])
        c.execute("UPDATE videos SET roteiro=? WHERE id=?", (json.dumps(roteiro, ensure_ascii=False), v["id"]))


# ---------- 2. Narração ----------
def narrar(pasta, cena):
    if render.arquivo_seguro(pasta, "falas.json") and render.arquivo_seguro(pasta, "narracao.wav"):
        return
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "narracao.json").write_text(json.dumps([f["texto"] for f in cena["dados"]["falas"]], ensure_ascii=False))
    cod, log = render.rodar(pasta, "python", "/fabrica/narrar.py", prazo=180)
    if cod:
        raise RuntimeError(f"Falha na narração: {log[-400:]}")


# ---------- 3. Código da cena ----------
def revisar_visual(v, cena, pasta, autor=""):
    """Um modelo com visão confere os quadros. Devolve a lista de problemas; None se ninguém pôde revisar."""
    imagens = []
    for nome, tipo in (("rascunho.png", "png"), ("rascunho_meio.jpg", "jpeg"), ("rascunho_fim.jpg", "jpeg")):
        arq = render.arquivo_seguro(pasta, nome)
        if arq:
            imagens.append({"type": "image_url", "image_url": {
                "url": f"data:image/{tipo};base64," + base64.b64encode(arq.read_bytes()).decode()}})
    if not imagens:
        return None
    d = cena["dados"]
    try:
        msg, _ = openrouter.conversar("visao", [{"role": "user", "content": [
            {"type": "text", "text":
             "Imagens de uma cena de vídeo educativo: um mosaico com 6 quadros em ordem de tempo, depois o quadro do meio e o "
             "quadro final ampliados. Primeiro preencha 'conferencias', item a item, sem supor que está certo: a reta passa pelos "
             "pontos que deveria? a tangente toca a curva no ponto marcado? cada número, medida e rótulo está no objeto certo? "
             "as contas fecham? a figura mostra o que a narração diz? Só depois decida.\n"
             "Reprove por defeito real e visível: figura, gráfico ou conta errada; rótulo no objeto errado; texto sobreposto, "
             "ilegível, cortado ou atravessado por linha; tela quase vazia o tempo todo. NÃO reprove por estilo, por quadros do "
             "mosaico pegos no meio de uma transição, nem por diferença do visual previsto que não gere erro. "
             "Em 'problemas', diga o elemento e a correção.\n"
             f"Cena: {d['titulo']}\nObjetivo: {d['objetivo']}\nVisual previsto: {d['visual']}\n"
             f"Narração: {' | '.join(f['texto'] for f in d['falas'])}"}, *imagens]}],
            [T_REVISAO], v["id"], "entregar_revisao", max_tokens=16000, prazo=240, rodadas=2, evitar=autor)
    except openrouter.SemModelo:
        return None
    a = _args(msg)
    if a.get("aprovado") is True:
        return []
    return [str(p)[:400] for p in a.get("problemas") or []][:6] or ["O revisor reprovou a cena sem detalhar."]


def codigo_reserva(cena):
    """Cena simples e garantida: título e um ponto por fala. Usada só se a IA não conseguir."""
    d = cena["dados"]
    itens = [(f["na_tela"][:60], f["formula"]) for f in d["falas"]]
    return f'''from manim import *
from fabrica_cena import CenaNarrada

ITENS = {itens!r}


class Cena(CenaNarrada):
    def construct(self):
        titulo = Text({d["titulo"][:60]!r}, font_size=38, color=BLUE)
        titulo.scale_to_fit_width(min(titulo.width, 12)).to_edge(UP, buff=0.5)
        linhas = VGroup()
        for texto, formula in ITENS:
            linha = Text(texto or " ", font_size=30)
            if formula:
                try:
                    linha = VGroup(linha, MathTex(formula, font_size=40, color=YELLOW)).arrange(DOWN, buff=0.2)
                except Exception:
                    pass  # LaTeX inválido: fica só o texto
            linhas.add(linha)
        linhas.arrange(DOWN, buff=0.45)
        linhas.scale_to_fit_height(min(linhas.height, 5)).scale_to_fit_width(min(linhas.width, 12)).shift(DOWN * 0.5)
        for i, linha in enumerate(linhas):
            self.fala(i)
            if i == 0:
                self.play(Write(titulo), run_time=0.8)
            self.play(FadeIn(linha, shift=UP * 0.2), run_time=0.8)
'''


def _avaliar(v, cena, pasta, codigo, n_render, autor=""):
    """Valida, renderiza e revisa. Devolve (resposta para o modelo, nota, avisos); nota None = não roda."""
    erros = validar(codigo, len(cena["dados"]["falas"]))
    if erros:
        return {"aprovada": False, "erros_de_validacao": erros[:10]}, None, []
    r = render.renderizar(pasta, codigo, "l", "rascunho")
    if not r["ok"]:
        return {"aprovada": False, "erro_de_execucao": r["erro"], "onde": r.get("onde")}, None, []
    limite = json.loads((pasta / "falas.json").read_text())[-1]["fim"] + 4
    layout = [json.dumps(p, ensure_ascii=False) for p in r.get("problemas", [])]
    ritmo = [f"Animações longas demais: {a['atraso']} s de atraso em {a['ponto']}; encurte os run_time anteriores." for a in r.get("atrasos", [])]
    if r["duracao"] > limite and not ritmo:
        ritmo = [f"A cena dura {r['duracao']} s, mas a narração acaba em {limite - 4:.1f} s."]
    # Problemas medidos são baratos de corrigir: o revisor só olha quando acabam (ou na reta final).
    visual = []
    if not layout and not ritmo or n_render >= 3:
        visual = revisar_visual(v, cena, pasta, autor)
    sem_revisao = visual is None
    avisos = layout + ritmo + (visual or []) + (["Cena sem revisão visual: nenhum modelo com visão respondeu."] if sem_revisao else [])
    nota = len(layout) + len(ritmo) + 2 * len(visual or [])
    # Sobreposição leve que o revisor viu e aceitou costuma ser proposital.
    so_sobreposicao = not ritmo and all('"sobreposição"' in p or '"linha_sobre_texto"' in p for p in layout)
    aprovada = not visual and (nota == 0 or (n_render >= 3 and so_sobreposicao and not sem_revisao))
    return {"aprovada": aprovada, "duracao": r["duracao"], "problemas_de_layout": layout, "problemas_de_ritmo": ritmo,
            "revisor_visual": visual or [], "instrucao": "" if aprovada else "Corrija e chame renderizar_cena com o código completo."}, \
        -1 if aprovada else nota, [] if aprovada else avisos


def programar(v, cena, pasta):
    d, n = cena["dados"], cena["n"]
    falas = json.loads((pasta / "falas.json").read_text())
    pedido = (f"Vídeo: {v['titulo']}\nCena {n}: {d['titulo']}\nObjetivo: {d['objetivo']}\nVisual: {d['visual']}\n\nFalas:\n" + "\n".join(
        f"- fala({i}) de {f['inicio']:.1f}s a {f['fim']:.1f}s: \"{f['texto']}\" | fórmula: {x['formula'] or '-'}"
        for i, (f, x) in enumerate(zip(falas, d["falas"]))) +
        "\n\nEscreva o código e chame renderizar_cena. Use as outras ferramentas só se tiver dúvida.")
    if cena["codigo"] and cena["pedido"]:
        pedido += f"\n\nEsta cena já existe; altere conforme o pedido: {cena['pedido']}\nCódigo atual:\n```python\n{cena['codigo']}\n```"
    msgs = [{"role": "system", "content": "Você programa cenas de vídeo educativo em Manim. Trabalhe só por ferramentas e "
             "corrija a cena até ser aprovada.\n\n" + GUIA}, {"role": "user", "content": pedido}]
    tools = [T_CENA] + ferramentas.esquemas("buscar_exemplos", "ver_documentacao")
    melhor, renders, modelo = None, 0, ""
    for _ in range(config.MAX_TURNOS):
        _conferir(v["id"])
        try:
            msg, modelo = openrouter.conversar("codigo", msgs, tools, v["id"])
        except openrouter.SemModelo:
            if melhor:
                break
            raise
        msgs.append(msg)
        if not msg.get("tool_calls"):
            msgs.append({"role": "user", "content": "Responda chamando a ferramenta renderizar_cena com o código completo."})
            continue
        for t in msg["tool_calls"]:
            nome = t["function"]["name"]
            try:
                args = json.loads(t["function"]["arguments"], strict=False)
                if nome != "renderizar_cena":
                    if nome not in ("buscar_exemplos", "ver_documentacao"):
                        raise ValueError(f"Ferramenta '{nome}' não existe.")
                    resp = ferramentas.executar(nome, args)
                elif not isinstance(args, dict) or not isinstance(args.get("codigo"), str):
                    raise ValueError("Envie o argumento 'codigo'.")
                else:
                    codigo = re.sub(r"^```(?:python)?\n|\n```\s*$", "", args["codigo"].strip())
                    renders += 1
                    resp, nota, avisos = _avaliar(v, cena, pasta, codigo, renders, modelo)
                    banco.mudar_cena(v["id"], n, renders=renders)
                    resumo = ("aprovada" if resp["aprovada"] else "não executou" if nota is None else f"{len(avisos)} problema(s)")
                    banco.evento(v["id"], f"Cena {n}, tentativa {renders} ({modelo}): {resumo}")
                    if nota is not None and (melhor is None or nota < melhor[0]):
                        melhor = (nota, codigo, avisos)
            except ValueError as e:
                resp = {"erro": str(e)}
            msgs.append({"role": "tool", "tool_call_id": t["id"], "content": json.dumps(resp, ensure_ascii=False)[:9000]})
        if melhor and melhor[0] == -1 or renders >= config.MAX_RENDERS:
            break
    if melhor:
        return melhor[1], "ia", melhor[2]
    codigo = codigo_reserva(cena)
    r = render.renderizar(pasta, codigo, "l", "rascunho")
    if not r["ok"]:
        raise RuntimeError(f"Cena {n}: nem a versão de reserva renderizou: {r['erro'][:300]}")
    return codigo, "reserva", ["A IA não conseguiu animar esta cena; foi usada a versão simples com texto."]


def produzir_cena(v, cena, pasta):
    _conferir(v["id"])
    narrar(pasta, cena)
    if cena["estado"] != "pronta":
        codigo, origem, avisos = programar(v, cena, pasta)
        (pasta / "final.mp4").unlink(missing_ok=True)
        banco.mudar_cena(v["id"], cena["n"], codigo=codigo, origem=origem, avisos=avisos, estado="pronta", pedido="")
    else:
        codigo = cena["codigo"]
    if not render.arquivo_seguro(pasta, "final.mp4"):
        _conferir(v["id"])
        r = render.renderizar(pasta, codigo, v["qualidade"], "final", prazo=900)
        if not r["ok"]:
            raise RuntimeError(f"Cena {cena['n']}: falha no render final: {r['erro'][:300]}")


# ---------- Orquestração ----------
def _conferir(vid):
    if banco.video(vid)["estado"] == "cancelado":
        raise Cancelado


def produzir(vid):
    """Produz (ou continua) um vídeo já reservado pelo trabalhador."""
    try:
        v = banco.video(vid)
        pasta = config.DADOS / "videos" / vid
        pasta.mkdir(parents=True, exist_ok=True)
        if not v["roteiro"]:
            banco.mudar_video(vid, etapa="roteiro")
            roteirizar(v)
            _conferir(vid)
        v = banco.video(vid)
        v["titulo"] = json.loads(v["roteiro"])["titulo"]
        banco.mudar_video(vid, etapa="cenas")
        with ThreadPoolExecutor(config.PARALELO) as ex:
            tarefas = [ex.submit(produzir_cena, v, c, pasta / "cenas" / str(c["n"])) for c in banco.cenas(vid)]
        falhas = [t.exception() for t in tarefas if t.exception()]
        if falhas:  # pausa (cota/modelos) tem prioridade sobre falha: retomar pode resolver
            raise next((f for f in falhas if isinstance(f, (Cancelado, openrouter.CotaEsgotada, openrouter.SemModelo))), falhas[0])
        _conferir(vid)
        banco.mudar_video(vid, etapa="montagem")
        cod, log = render.rodar(pasta, "python", "/fabrica/montar.py", v["qualidade"], prazo=900, cpus="3")
        if cod or not render.arquivo_seguro(pasta, "video.mp4"):
            raise RuntimeError(f"Falha na montagem: {log[-400:]}")
        _conferir(vid)
        banco.mudar_video(vid, estado="pronto", etapa="", duracao_final=json.loads(log.splitlines()[-1])["duracao"])
        banco.evento(vid, "Vídeo pronto")
    except Cancelado:
        banco.evento(vid, "Cancelado")
    except openrouter.CotaEsgotada as e:
        banco.mudar_video(vid, estado="pausado", erro=str(e), retomar_apos=e.retomar_apos)
        banco.evento(vid, f"Pausado: {e}")
    except openrouter.SemModelo as e:
        pausas = banco.sql("SELECT COUNT(*) n FROM eventos WHERE video=? AND texto LIKE 'Pausado: Nenhum modelo%'", vid)[0]["n"]
        banco.mudar_video(vid, erro=str(e)[:500], retomar_apos=time.time() + 900, estado="falhou" if pausas >= 8 else "pausado")
        banco.evento(vid, f"Pausado: {e}"[:500])
    except Exception as e:  # noqa: BLE001 - um vídeo com defeito não pode derrubar a fila
        banco.mudar_video(vid, estado="falhou", erro=f"{type(e).__name__}: {e}"[:800])
        banco.evento(vid, f"Falhou: {e}"[:500])
