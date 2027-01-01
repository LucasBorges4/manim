"""Consome a fila. Só um por pasta de dados, garantido por trava de arquivo."""
import fcntl
import time

from . import banco, config, pipeline


def _travar():
    config.DADOS.mkdir(parents=True, exist_ok=True)
    f = open(config.DADOS / "trabalhador.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except BlockingIOError:
        f.close()
        return None


def ativo():
    f = _travar()
    if f:
        f.close()
    return f is None


def trabalhar(uma_vez=False):
    trava = _travar()
    if not trava:
        raise SystemExit("Já existe um trabalhador ativo nesta pasta de dados.")
    # Com a trava em mãos, "produzindo" só pode ser sobra de uma queda: continua de onde parou.
    banco.sql("UPDATE videos SET estado='na_fila' WHERE estado='produzindo'")
    while True:
        vid = banco.proximo()
        if vid:
            print(f"Produzindo {vid}", flush=True)
            pipeline.produzir(vid)
            v = banco.video(vid)
            print(f"{vid}: {v['estado']} {v['erro']}", flush=True)
        elif uma_vez:
            return
        else:
            time.sleep(3)
