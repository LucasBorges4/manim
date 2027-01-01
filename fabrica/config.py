"""Configuração por variáveis de ambiente (ver docs/FABRICA.md)."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS = Path(os.environ.get("FABRICA_DADOS", RAIZ / "dados")).resolve()
IMAGEM = os.environ.get("FABRICA_IMAGEM", "fabrica-manim:1")
PARALELO = int(os.environ.get("FABRICA_PARALELO", "2"))
MAX_TURNOS = int(os.environ.get("FABRICA_MAX_TURNOS", "14"))
MAX_RENDERS = int(os.environ.get("FABRICA_MAX_RENDERS", "6"))
RESERVA_DIARIA = int(os.environ.get("FABRICA_RESERVA_DIARIA", "20"))
POR_MINUTO = int(os.environ.get("FABRICA_POR_MINUTO", "18"))  # limite do OpenRouter: 20
TOKEN = os.environ.get("FABRICA_TOKEN", "")


def _lista(papel, padrao):
    v = os.environ.get(f"FABRICA_MODELOS_{papel}", "")
    return [m.strip() for m in v.split(",") if m.strip()] or padrao


_PARTICLE = "particle-ai/particle-1:free"
_VL = "nvidia/nemotron-3.5-super-vl:free"
_ULTRA = "nvidia/nemotron-3-ultra-550b-a55b:free"
_INTELLECT = "prime-intellect/intellect-4:free"
_GLM = "z-ai/glm-5.3:free"
_GEMMA = "google/gemma-4-31b-it:free"

# Ordem de preferência por papel; quem está fora do ar ou limitado é pulado.
MODELOS = {
    "roteiro": _lista("ROTEIRO", [_GLM, _ULTRA, _VL, _INTELLECT, _PARTICLE]),
    "parecer": _lista("PARECER", [_VL, _INTELLECT, _ULTRA, _GLM]),
    "codigo": _lista("CODIGO", [_PARTICLE, _GLM, _INTELLECT, _VL, _ULTRA]),
    "visao": _lista("VISAO", [_VL, _GEMMA, "google/gemma-4-26b-a4b-it:free",
                              "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", _PARTICLE]),
}
