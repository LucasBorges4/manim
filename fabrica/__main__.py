"""Linha de comando: python -m fabrica --help"""
import argparse
import json
import sys

from . import ferramentas, mcp, render, trabalhador


def main():
    p = argparse.ArgumentParser(prog="fabrica", description="Fábrica de vídeos em Manim")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="comando")
    sub.add_parser("preparar", help="constrói a imagem Docker isolada")
    t = sub.add_parser("trabalhar", help="produz os vídeos da fila")
    t.add_argument("--uma-vez", action="store_true", help="sai quando a fila esvaziar")
    sub.add_parser("mcp", help="servidor MCP por stdio")
    for nome, f in ferramentas.REGISTRO.items():
        s = sub.add_parser(nome, help=f["descricao"])
        for k, d in f["esquema"]["properties"].items():
            obrig = k in f["esquema"]["required"]
            s.add_argument(k if obrig else f"--{k}", type=int if d["type"] == "integer" else str,
                           help=d["description"], choices=d.get("enum"))
    a = vars(p.parse_args())
    cmd = a.pop("cmd")
    if cmd == "preparar":
        render.construir_imagem()
    elif cmd == "trabalhar":
        trabalhador.trabalhar(a["uma_vez"])
    elif cmd == "mcp":
        mcp.servir()
    else:
        try:
            r = ferramentas.executar(cmd, {k: v for k, v in a.items() if v is not None})
        except (ValueError, RuntimeError) as e:
            sys.exit(f"Erro: {e}")
        print(json.dumps(r, ensure_ascii=False, indent=2))


main()
