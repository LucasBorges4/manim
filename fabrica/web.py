"""Painel e API HTTP da fábrica."""
import hmac

from flask import Blueprint, jsonify, render_template, request, send_from_directory

from . import banco, config, ferramentas, trabalhador

bp = Blueprint("fabrica", __name__)
ARQUIVOS = {"video.mp4", "video.srt", "video.vtt"}


def autorizado():
    dado = request.headers.get("X-Token") or request.cookies.get("fabrica_token") or ""
    return not config.TOKEN or hmac.compare_digest(dado.encode(), config.TOKEN.encode())


@bp.before_app_request
def _exigir_token():
    """Com FABRICA_TOKEN definido, protege toda a API e os vídeos do site."""
    livre = request.path == "/api/fabrica/entrar"
    if request.path.startswith(("/api/", "/fabrica/arquivos/", "/renders/")) and not livre and not autorizado():
        return jsonify({"error": "Token ausente ou inválido."}), 401


@bp.get("/fabrica")
def painel():
    return render_template("fabrica.html")


@bp.post("/api/fabrica/entrar")
def entrar():
    token = str((request.get_json(silent=True) or {}).get("token", ""))
    if not config.TOKEN or not hmac.compare_digest(token.encode(), config.TOKEN.encode()):
        return jsonify({"error": "Token inválido."}), 401
    r = jsonify({"ok": True})
    r.set_cookie("fabrica_token", token, httponly=True, samesite="Strict", secure=request.is_secure, max_age=30 * 86400)
    return r


@bp.get("/api/fabrica/ferramentas")
def listar():
    return jsonify({"ferramentas": ferramentas.esquemas(), "trabalhador_ativo": trabalhador.ativo()})


@bp.post("/api/fabrica/ferramentas/<nome>")
def chamar(nome):
    # Exigir JSON impede que outro site dispare ações por formulário (CSRF).
    args = request.get_json(silent=True)
    if not request.is_json or not isinstance(args, dict):
        return jsonify({"error": "Envie um objeto JSON."}), 400
    try:
        return jsonify(ferramentas.executar(nome, args))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except (RuntimeError, OSError) as e:
        return jsonify({"error": str(e)}), 502


@bp.get("/fabrica/arquivos/<vid>/<nome>")
def arquivo(vid, nome):
    if nome not in ARQUIVOS:
        return jsonify({"error": "Arquivo não encontrado."}), 404
    try:
        banco.video(vid)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    return send_from_directory(config.DADOS / "videos" / vid, nome, as_attachment="baixar" in request.args,
                               download_name=f"{vid}.{nome.split('.')[1]}")
