"""Cliente do OpenRouter restrito a modelos gratuitos.

- recusa qualquer modelo sem o sufixo `:free`;
- respeita o limite por minuto (contado no banco, vale entre processos) e o diário;
- em erro ou limite, põe o modelo de castigo e passa para o próximo da lista.
"""
import json
import os
import threading
import time
import urllib.error
import urllib.request

from . import banco, config

URL = "https://openrouter.ai/api/v1"
_castigo = {}
_trava = threading.Lock()
_cache = {}


class CotaEsgotada(Exception):
    def __init__(self, msg, retomar_apos):
        super().__init__(msg)
        self.retomar_apos = retomar_apos


class SemModelo(Exception):
    """Todos os modelos do papel falharam nas tentativas permitidas."""


def _http(caminho, corpo=None, prazo=30):
    chave = os.environ.get("OPENROUTER_API_KEY", "")
    if not chave:
        raise RuntimeError("Defina OPENROUTER_API_KEY.")
    req = urllib.request.Request(URL + caminho, json.dumps(corpo).encode() if corpo else None,
                                 {"Authorization": f"Bearer {chave}", "Content-Type": "application/json"})
    fim = time.time() + prazo
    dados = b""
    # O servidor manda espaços para manter a conexão viva: o prazo total é controlado aqui.
    with urllib.request.urlopen(req, timeout=min(prazo, 90)) as r:
        while True:
            pedaco = r.read1(65536)
            if not pedaco:
                break
            dados += pedaco
            if time.time() > fim:
                raise TimeoutError(f"sem resposta completa em {prazo} s")
    return json.loads(dados)


def _com_cache(nome, validade, f):
    with _trava:
        t, v = _cache.get(nome, (0, None))
        if time.time() - t > validade:
            v = f()
            _cache[nome] = (time.time(), v)
        return v


def modelos_gratuitos():
    def buscar():
        return [{"id": m["id"], "contexto": m["context_length"],
                 "ferramentas": "tools" in m.get("supported_parameters", []),
                 "imagem": "image" in m["architecture"]["input_modalities"]}
                for m in _http("/models")["data"] if m["id"].endswith(":free")]
    return _com_cache("modelos", 3600, buscar)


def cota():
    d = _http("/key")["data"].get("free_model_daily_requests") or {}
    return {"usadas": d.get("used"), "limite": d.get("limit"), "restantes": d.get("remaining")}


def _virada_do_dia():
    return (int(time.time() // 86400) + 1) * 86400 + 120


def _conferir_cota():
    try:
        resta = _com_cache("cota", 60, cota)["restantes"]
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError):
        return  # sem informação, a própria chamada dirá se acabou
    if resta is not None and resta <= config.RESERVA_DIARIA:
        raise CotaEsgotada(f"Restam {resta} chamadas gratuitas hoje.", _virada_do_dia())


def _vaga_no_minuto():
    while True:
        with _trava:
            r = banco.sql("SELECT COUNT(*) n, MIN(quando) m FROM chamadas WHERE quando>?", time.time() - 60)[0]
            if r["n"] < config.POR_MINUTO:
                # reserva a vaga já; o registro é completado depois da resposta
                with banco.conexao() as c:
                    return c.execute("INSERT INTO chamadas(quando) VALUES(?)", (time.time(),)).lastrowid
        time.sleep(max(1, r["m"] + 60 - time.time()))


def conversar(papel, mensagens, ferramentas=None, video="", obrigar=None, max_tokens=24000, prazo=420, rodadas=3, evitar=""):
    """Devolve (mensagem do assistente, modelo). Troca de modelo sozinho em caso de falha.

    `evitar` vai para o fim da lista: quem escreveu não deve ser o revisor, se houver outro."""
    vivos = {m["id"]: m for m in modelos_gratuitos()}
    lista = [m for m in config.MODELOS[papel] if m.endswith(":free") and m in vivos
             and (papel != "visao" or vivos[m]["imagem"])]
    if not lista:  # a oferta gratuita muda com frequência: usa o que houver
        lista = [i for i, m in vivos.items() if m["ferramentas"] and (papel != "visao" or m["imagem"])][:5]
    lista.sort(key=lambda m: m == evitar)
    ultimo = "nenhum modelo gratuito disponível"
    for rodada in range(rodadas):
        for modelo in lista:
            if _castigo.get(modelo, 0) > time.time():
                continue
            _conferir_cota()
            vaga = _vaga_no_minuto()
            corpo = {"model": modelo, "messages": mensagens, "max_tokens": max_tokens}
            if ferramentas:
                corpo["tools"] = ferramentas
                if obrigar:
                    corpo["tool_choice"] = {"type": "function", "function": {"name": obrigar}}
            ini, erro, tokens, espera = time.time(), "", 0, 60
            try:
                d = _http("/chat/completions", corpo, prazo)
                if "error" in d:
                    raise ValueError(str(d["error"].get("message"))[:300])
                tokens = (d.get("usage") or {}).get("completion_tokens", 0)
                escolha = d["choices"][0]
                msg = escolha["message"]
                if escolha.get("finish_reason") == "length":
                    raise ValueError("resposta cortada pelo limite de tokens")
                if not msg.get("tool_calls") and (obrigar or not (msg.get("content") or "").strip()):
                    raise ValueError("resposta sem conteúdo ou sem a ferramenta pedida")
                limpa = {"role": "assistant", "content": msg.get("content") or ""}
                if msg.get("tool_calls"):
                    limpa["tool_calls"] = [{"id": t["id"], "type": "function", "function": {
                        "name": t["function"]["name"], "arguments": t["function"].get("arguments") or "{}"}}
                        for t in msg["tool_calls"]]
                return limpa, modelo
            except urllib.error.HTTPError as e:
                detalhe = e.read().decode(errors="replace")[:600]
                erro = f"HTTP {e.code}: {detalhe}"
                if e.code == 401:
                    raise RuntimeError("OPENROUTER_API_KEY recusada pelo OpenRouter.") from e
                if e.code == 429 and "per-day" in detalhe:
                    raise CotaEsgotada("Limite diário gratuito atingido.", _virada_do_dia()) from e
                espera = 600 if e.code in (400, 402, 403, 404) else 45 * (rodada + 1)
            except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, TypeError) as e:
                erro = f"{type(e).__name__}: {e}"
            finally:
                banco.sql("UPDATE chamadas SET video=?,papel=?,modelo=?,ok=?,ms=?,tokens=?,erro=? WHERE rowid=?",
                          video, papel, modelo, int(not erro), int((time.time() - ini) * 1000), tokens, erro[:400], vaga)
            ultimo = f"{modelo}: {erro[:200]}"
            _castigo[modelo] = time.time() + espera
        if rodada < rodadas - 1:
            prazos = [_castigo.get(m, 0) for m in lista]
            time.sleep(min(90, max(2, min(prazos) - time.time())))
    raise SemModelo(f"Nenhum modelo respondeu. Último erro: {ultimo}")
