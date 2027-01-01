"""Executa etapas em containers descartáveis, sem rede e sem acesso ao servidor."""
import json
import os
import subprocess
import uuid
from pathlib import Path

from . import config


def construir_imagem():
    subprocess.run(["docker", "build", "-t", config.IMAGEM, str(Path(__file__).parent / "sandbox")], check=True)


def rodar(pasta, *comando, prazo=240, cpus="1.5", memoria="2g"):
    """Roda um comando com `pasta` montada em /trabalho. Devolve (código, saída)."""
    nome = "fabrica-" + uuid.uuid4().hex[:12]
    cmd = ["docker", "run", "--rm", "--name", nome, "--network", "none", "--read-only",
           "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", "256",
           "--cpus", cpus, "--memory", memoria, "--memory-swap", memoria,
           "--ulimit", "fsize=2000000000", "--tmpfs", "/tmp:size=1g,mode=1777",
           "--user", f"{os.getuid()}:{os.getgid()}"]
    if pasta:
        cmd += ["-v", f"{Path(pasta).resolve()}:/trabalho:Z"]
    try:
        r = subprocess.run(cmd + [config.IMAGEM, *comando], capture_output=True, text=True,
                           timeout=prazo, errors="replace")
        return r.returncode, (r.stdout[-6000:] + r.stderr[-3000:]).strip()
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", nome], capture_output=True)
        return 124, f"Passou do limite de {prazo} s."


def arquivo_seguro(pasta, nome):
    """Caminho de um arquivo criado no container; recusa links, que apontariam para o servidor."""
    p = Path(pasta) / nome
    return p if p.is_file() and not p.is_symlink() else None


def renderizar(pasta, codigo, qualidade="l", saida="rascunho", classe=None, prazo=240):
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    for fim in (".json", ".mp4", ".png", "_meio.jpg", "_fim.jpg"):
        (pasta / f"{saida}{fim}").unlink(missing_ok=True)
    (pasta / "cena.py").unlink(missing_ok=True)
    (pasta / "cena.py").write_text(codigo, encoding="utf-8")
    cod, log = rodar(pasta, "python", "/fabrica/executar.py", qualidade, saida, *([classe] if classe else []),
                     prazo=prazo)
    rel = arquivo_seguro(pasta, f"{saida}.json")
    if not rel:
        motivo = "memória insuficiente" if cod == 137 else log[-800:]
        return {"ok": False, "erro": f"Render interrompido (código {cod}): {motivo}", "onde": []}
    try:
        r = json.loads(rel.read_text()[:60000])
    except ValueError:
        return {"ok": False, "erro": "Relatório do render inválido.", "onde": []}
    if r.get("ok") and not arquivo_seguro(pasta, f"{saida}.mp4"):
        return {"ok": False, "erro": "O render não produziu vídeo.", "onde": []}
    return r


def documentar(simbolo):
    return rodar(None, "python", "/fabrica/documentar.py", simbolo, prazo=60)[1][:3000]
