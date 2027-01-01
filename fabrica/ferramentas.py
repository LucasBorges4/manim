"""Funções de ferramenta (tool functions) da fábrica.

Um registro só, com esquema JSON, usado de quatro formas: pelo agente de IA que
programa as cenas, pela linha de comando, pela API HTTP e pelo servidor MCP.
"""
import json
import re
import shutil
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

from . import banco, config, openrouter, render

REGISTRO = {}


def ferramenta(descricao, obrigatorios=(), **params):
    def registrar(f):
        REGISTRO[f.__name__] = {"f": f, "descricao": descricao, "esquema": {
            "type": "object", "properties": params, "required": list(obrigatorios),
            "additionalProperties": False}}
        return f
    return registrar


def texto(d, **extra):
    return {"type": "string", "description": d, **extra}


def inteiro(d, **extra):
    return {"type": "integer", "description": d, **extra}


def esquemas(*nomes):
    """Esquemas no formato de tools do OpenRouter/OpenAI."""
    return [{"type": "function", "function": {"name": n, "description": REGISTRO[n]["descricao"],
             "parameters": REGISTRO[n]["esquema"]}} for n in (nomes or REGISTRO)]


def executar(nome, args):
    """Valida os argumentos e executa. Argumento errado vira ValueError com explicação."""
    if nome not in REGISTRO:
        raise ValueError(f"Ferramenta '{nome}' não existe. Disponíveis: {', '.join(REGISTRO)}")
    esq = REGISTRO[nome]["esquema"]
    if not isinstance(args, dict):
        raise ValueError("Os argumentos devem ser um objeto JSON.")
    for o in esq["required"]:
        if args.get(o) in (None, ""):
            raise ValueError(f"Falta o argumento '{o}'.")
    for k, v in args.items():
        p = esq["properties"].get(k)
        if not p:
            raise ValueError(f"Argumento desconhecido: '{k}'.")
        tipo = {"string": str, "integer": int}[p["type"]]
        if not isinstance(v, tipo) or isinstance(v, bool):
            raise ValueError(f"'{k}' deve ser {p['type']}.")
        if "enum" in p and v not in p["enum"]:
            raise ValueError(f"'{k}' deve ser um de: {', '.join(p['enum'])}.")
        if "minimum" in p and not p["minimum"] <= v <= p["maximum"]:
            raise ValueError(f"'{k}' deve ficar entre {p['minimum']} e {p['maximum']}.")
        if tipo is str and len(v) > p.get("maxLength", 2000):
            raise ValueError(f"'{k}' é longo demais.")
    return REGISTRO[nome]["f"](**args)


# ---------- Apoio à escrita de cenas ----------
def _sem_acento(s):
    return unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode()


@lru_cache
def _acervo():
    if str(config.RAIZ) not in sys.path:
        sys.path.insert(0, str(config.RAIZ))
    from manim_snippets import manifest_for_ai as snippets
    from manim_templates import manifest_for_ai as templates
    itens = [(s["title"], s["description"] + " " + " ".join(s["tags"]), s["example_code"]) for s in snippets()["snippets"]]
    itens += [(t["title"], t["description"], t["example_code"]) for t in templates()["templates"]]
    return itens


@ferramenta("Busca exemplos de código Manim já testados no acervo (títulos, gráficos, transformações, destaques).",
            ["consulta"], consulta=texto("Palavras-chave, ex.: 'gráfico função' ou 'transformar equação'", maxLength=200))
def buscar_exemplos(consulta):
    termos = [t[:6] for t in re.findall(r"\w{3,}", _sem_acento(consulta))]
    notas = []
    for titulo, desc, codigo in _acervo():
        alvo_t, alvo_d, alvo_c = _sem_acento(titulo), _sem_acento(desc), codigo.lower()
        nota = sum(3 * (t in alvo_t) + 2 * (t in alvo_d) + (t in alvo_c) for t in termos)
        if nota:
            notas.append((nota, titulo, codigo))
    notas.sort(key=lambda x: -x[0])
    return {"exemplos": [{"titulo": t, "codigo": c[:2500]} for _, t, c in notas[:3]],
            "titulos_do_acervo": [t for t, _, _ in _acervo()] if not notas else []}


@ferramenta("Mostra a assinatura e a documentação reais de um símbolo do Manim instalado.",
            ["simbolo"], simbolo=texto("Ex.: 'Axes.plot', 'TransformMatchingTex'", maxLength=80))
def ver_documentacao(simbolo):
    if not re.fullmatch(r"[A-Za-z][\w.]*", simbolo):
        raise ValueError("Informe só o nome do símbolo, ex.: Axes.plot")
    return {"documentacao": render.documentar(simbolo)}


@ferramenta("Renderiza uma cena Manim avulsa em ambiente isolado e devolve o relatório de erros e de layout.",
            ["codigo"], codigo=texto("Código Python completo com uma classe Scene", maxLength=100000),
            qualidade=texto("l=480p, m=720p, h=1080p", enum=["l", "m", "h"]))
def renderizar_codigo(codigo, qualidade="l"):
    import uuid
    pasta = config.DADOS / "avulsos" / uuid.uuid4().hex[:12]
    r = render.renderizar(pasta, codigo, qualidade, "video")
    if r["ok"]:
        r["arquivo"] = str(pasta / "video.mp4")
    return r


# ---------- Gestão da produção ----------
@ferramenta("Põe um novo vídeo na fila de produção.", ["tema"],
            tema=texto("O que o vídeo deve explicar", maxLength=3000),
            publico=texto("Para quem é o vídeo", maxLength=200),
            duracao=inteiro("Duração desejada em segundos", minimum=20, maximum=600),
            qualidade=texto("l=480p, m=720p, h=1080p", enum=["l", "m", "h"]))
def criar_video(tema, publico="estudantes do ensino médio", duracao=75, qualidade="m"):
    return {"id": banco.criar_video(tema.strip(), publico, duracao, qualidade), "estado": "na_fila"}


@ferramenta("Lista os vídeos, do mais novo para o mais antigo.",
            estado=texto("Filtra por estado", enum=list(banco.ESTADOS)),
            limite=inteiro("Máximo de itens", minimum=1, maximum=200))
def listar_videos(estado=None, limite=30):
    r = banco.sql("""SELECT id, tema, estado, etapa, erro, qualidade, duracao, duracao_final, criado,
                  json_extract(roteiro,'$.titulo') titulo FROM videos
                  WHERE (? IS NULL OR estado=?) ORDER BY criado DESC LIMIT ?""", estado, estado, limite)
    return {"videos": r}


@ferramenta("Mostra a situação de um vídeo: cenas, avisos, últimos eventos e uso de IA.",
            ["id"], id=texto("Identificador do vídeo"))
def status_video(id):
    v = banco.video(id)
    roteiro = json.loads(v.pop("roteiro") or "null")
    arq = config.DADOS / "videos" / id / "video.mp4"
    uso = banco.sql("SELECT COUNT(*) chamadas, SUM(ok=0) falhas, SUM(tokens) tokens FROM chamadas WHERE video=?", id)[0]
    return {**v, "titulo": (roteiro or {}).get("titulo"), "avisos": (roteiro or {}).get("avisos", []),
            "arquivo": str(arq) if v["estado"] == "pronto" and arq.exists() else None,
            "cenas": [{"n": c["n"], "titulo": c["dados"]["titulo"], "estado": c["estado"], "origem": c["origem"],
                       "renders": c["renders"], "avisos": c["avisos"]} for c in banco.cenas(id)],
            "uso": uso, "eventos": banco.sql(
                "SELECT quando, texto FROM eventos WHERE video=? ORDER BY quando DESC LIMIT 15", id)}


@ferramenta("Mostra o roteiro e o código Manim de uma cena.", ["id", "cena"],
            id=texto("Identificador do vídeo"), cena=inteiro("Número da cena, a partir de 1"))
def ver_cena(id, cena):
    c = next((c for c in banco.cenas(id) if c["n"] == cena), None)
    if not c:
        raise ValueError(f"O vídeo '{id}' não tem a cena {cena}.")
    return {**c["dados"], "codigo": c["codigo"], "avisos": c["avisos"]}


@ferramenta("Refaz uma cena de um vídeo terminado, com uma instrução opcional, e remonta o vídeo.",
            ["id", "cena"], id=texto("Identificador do vídeo"), cena=inteiro("Número da cena, a partir de 1"),
            pedido=texto("O que mudar na animação"))
def regerar_cena(id, cena, pedido=""):
    if banco.video(id)["estado"] not in ("pronto", "falhou", "cancelado"):
        raise ValueError("Só é possível refazer cenas de um vídeo parado (pronto, falhou ou cancelado).")
    ver_cena(id, cena)
    (config.DADOS / "videos" / id / "cenas" / str(cena) / "final.mp4").unlink(missing_ok=True)
    banco.mudar_cena(id, cena, estado="pendente", pedido=pedido, renders=0)
    banco.mudar_video(id, estado="na_fila", etapa="", erro="")
    return {"id": id, "estado": "na_fila"}


@ferramenta("Recoloca na fila um vídeo parado; continua de onde parou.", ["id"], id=texto("Identificador do vídeo"))
def retomar_video(id):
    if banco.video(id)["estado"] not in ("pausado", "falhou", "cancelado"):
        raise ValueError("Só é possível retomar vídeos pausados, com falha ou cancelados.")
    banco.mudar_video(id, estado="na_fila", erro="", retomar_apos=0)
    return {"id": id, "estado": "na_fila"}


@ferramenta("Cancela um vídeo; o que já foi feito é mantido.", ["id"], id=texto("Identificador do vídeo"))
def cancelar_video(id):
    if banco.video(id)["estado"] in ("pronto", "cancelado"):
        raise ValueError("Este vídeo já terminou.")
    banco.mudar_video(id, estado="cancelado")
    return {"id": id, "estado": "cancelado"}


@ferramenta("Lista os modelos gratuitos disponíveis agora e o desempenho de cada um nesta fábrica.")
def listar_modelos():
    uso = {r["modelo"]: r for r in banco.sql("""SELECT modelo, COUNT(*) chamadas, ROUND(AVG(ok)*100) sucesso_pct,
           ROUND(AVG(CASE WHEN ok THEN ms END)/1000) segundos FROM chamadas WHERE modelo IS NOT NULL GROUP BY modelo""")}
    return {"papeis": config.MODELOS, "disponiveis": [
        {**m, **{k: v for k, v in uso.get(m["id"], {}).items() if k != "modelo"}} for m in openrouter.modelos_gratuitos()]}


@ferramenta("Mostra quantas chamadas gratuitas ainda restam hoje no OpenRouter.")
def cota_do_dia():
    return openrouter.cota()


@ferramenta("Apaga definitivamente um vídeo parado e seus arquivos.", ["id", "confirmar"],
            id=texto("Identificador do vídeo"), confirmar=texto("Repita o identificador para confirmar"))
def apagar_video(id, confirmar):
    if confirmar != id:
        raise ValueError("A confirmação não confere com o identificador.")
    if banco.video(id)["estado"] == "produzindo":
        raise ValueError("Cancele o vídeo antes de apagar.")
    for t, c in (("cenas", "video"), ("eventos", "video"), ("videos", "id")):
        banco.sql(f"DELETE FROM {t} WHERE {c}=?", id)
    shutil.rmtree(Path(config.DADOS) / "videos" / id, ignore_errors=True)
    return {"id": id, "apagado": True}
