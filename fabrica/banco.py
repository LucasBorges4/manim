"""Estado dos vídeos em SQLite: é o que permite pausar, retomar e auditar."""
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager

from . import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS videos(
  id TEXT PRIMARY KEY, tema TEXT NOT NULL, publico TEXT NOT NULL, duracao INTEGER NOT NULL,
  qualidade TEXT NOT NULL, estado TEXT NOT NULL, etapa TEXT DEFAULT '', erro TEXT DEFAULT '',
  retomar_apos REAL DEFAULT 0, roteiro TEXT, duracao_final REAL, criado REAL, atualizado REAL);
CREATE TABLE IF NOT EXISTS cenas(
  video TEXT, n INTEGER, dados TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'pendente',
  codigo TEXT, origem TEXT, renders INTEGER DEFAULT 0, avisos TEXT DEFAULT '[]', pedido TEXT DEFAULT '',
  PRIMARY KEY(video, n));
CREATE TABLE IF NOT EXISTS chamadas(
  quando REAL, video TEXT, papel TEXT, modelo TEXT, ok INTEGER, ms INTEGER, tokens INTEGER, erro TEXT);
CREATE TABLE IF NOT EXISTS eventos(quando REAL, video TEXT, texto TEXT);
CREATE INDEX IF NOT EXISTS i_chamadas ON chamadas(quando);
CREATE INDEX IF NOT EXISTS i_eventos ON eventos(video, quando);
"""
ESTADOS = ("na_fila", "produzindo", "pausado", "pronto", "falhou", "cancelado")
_pronto = set()


@contextmanager
def conexao():
    config.DADOS.mkdir(parents=True, exist_ok=True)
    arq = config.DADOS / "fabrica.db"
    c = sqlite3.connect(arq, timeout=30)
    c.row_factory = sqlite3.Row
    try:
        if str(arq) not in _pronto:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(ESQUEMA)
            _pronto.add(str(arq))
        with c:
            yield c
    finally:
        c.close()


def sql(q, *a):
    with conexao() as c:
        return [dict(r) for r in c.execute(q, a).fetchall()]


def criar_video(tema, publico, duracao, qualidade):
    vid = time.strftime("%Y%m%d-") + uuid.uuid4().hex[:6]
    agora = time.time()
    sql("INSERT INTO videos(id,tema,publico,duracao,qualidade,estado,criado,atualizado) VALUES(?,?,?,?,?,?,?,?)",
        vid, tema, publico, duracao, qualidade, "na_fila", agora, agora)
    return vid


def video(vid):
    r = sql("SELECT * FROM videos WHERE id=?", vid)
    if not r:
        raise ValueError(f"Vídeo '{vid}' não encontrado.")
    return r[0]


def cenas(vid):
    r = sql("SELECT * FROM cenas WHERE video=? ORDER BY n", vid)
    for c in r:
        c["dados"], c["avisos"] = json.loads(c["dados"]), json.loads(c["avisos"])
    return r


def _atualizar(tabela, onde, chaves, campos):
    campos = {k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in campos.items()}
    sql(f"UPDATE {tabela} SET {','.join(k + '=?' for k in campos)} WHERE {onde}", *campos.values(), *chaves)


def mudar_video(vid, **campos):
    _atualizar("videos", "id=?", (vid,), {**campos, "atualizado": time.time()})


def mudar_cena(vid, n, **campos):
    _atualizar("cenas", "video=? AND n=?", (vid, n), campos)


def evento(vid, texto):
    sql("INSERT INTO eventos VALUES(?,?,?)", time.time(), vid, texto)


def proximo():
    """Reserva o próximo vídeo da fila de forma atômica."""
    with conexao() as c:
        r = c.execute("""UPDATE videos SET estado='produzindo', erro='', atualizado=? WHERE id=(
            SELECT id FROM videos WHERE estado='na_fila' OR (estado='pausado' AND retomar_apos<=?)
            ORDER BY criado LIMIT 1) RETURNING id""", (time.time(), time.time())).fetchone()
        return r["id"] if r else None
