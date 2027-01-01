"""Lê /trabalho/narracao.json ([texto, ...]) e gera narracao.wav + falas.json."""
import json
import subprocess
import wave
from pathlib import Path

T = Path("/trabalho")
PAUSA, ABERTURA = 0.35, 0.5
textos = json.loads((T / "narracao.json").read_text())
partes = []
for i, t in enumerate(textos):
    arq = f"/tmp/f{i}.wav"
    subprocess.run(["/opt/piper/bin/piper", "-m", "/opt/vozes/pt_BR-faber-medium.onnx", "-f", arq],
                   input=t.replace("\n", " ").encode(), check=True, capture_output=True)
    with wave.open(arq) as w:
        params = w.getparams()
        partes.append(w.readframes(w.getnframes()))
taxa = params.framerate * params.sampwidth * params.nchannels


def silencio(s):
    return b"\0" * (int(params.framerate * s) * params.sampwidth * params.nchannels)


falas, dados = [], silencio(ABERTURA)
for t, p in zip(textos, partes):
    ini = len(dados) / taxa
    dados += p
    falas.append({"texto": t, "inicio": round(ini, 3), "fim": round(len(dados) / taxa, 3)})
    dados += silencio(PAUSA)
with wave.open(str(T / "narracao.wav"), "wb") as w:
    w.setparams(params)
    w.writeframes(dados)
(T / "falas.json").write_text(json.dumps(falas, ensure_ascii=False))
