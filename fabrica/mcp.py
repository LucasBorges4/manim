"""Servidor MCP por stdio: deixa Claude Code, opencode etc. operarem a fábrica."""
import json
import sys

from . import ferramentas


def responder(m):
    metodo, p = m.get("method"), m.get("params") or {}
    if metodo == "initialize":
        return {"protocolVersion": p.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                "serverInfo": {"name": "fabrica-manim", "version": "1.0"}}
    if metodo == "ping":
        return {}
    if metodo == "tools/list":
        return {"tools": [{"name": n, "description": f["descricao"], "inputSchema": f["esquema"]}
                          for n, f in ferramentas.REGISTRO.items()]}
    if metodo == "tools/call":
        try:
            r, erro = ferramentas.executar(p.get("name"), p.get("arguments") or {}), False
        except Exception as e:  # noqa: BLE001 - o erro vai para o agente, não derruba o servidor
            r, erro = {"erro": str(e)}, True
        return {"content": [{"type": "text", "text": json.dumps(r, ensure_ascii=False)}], "isError": erro}
    return None


def servir(entrada=sys.stdin, saida=sys.stdout):
    for linha in entrada:
        if not linha.strip():
            continue
        try:
            m = json.loads(linha)
        except ValueError:
            continue
        if "id" not in m:
            continue  # notificação
        r = responder(m)
        corpo = {"result": r} if r is not None else {"error": {"code": -32601, "message": "método desconhecido"}}
        saida.write(json.dumps({"jsonrpc": "2.0", "id": m["id"], **corpo}, ensure_ascii=False) + "\n")
        saida.flush()
