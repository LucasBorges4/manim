"""
Servidor Flask para o estúdio de animações Manim.
Recebe parâmetros de templates, gera código Python, executa Manim e retorna o vídeo.
"""
import os
import re
import shutil
import uuid
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory, render_template

from manim_templates import (
    TEMPLATES, generate_code, get_template_meta, get_scene_class,
    get_template_detail, manifest_for_ai as templates_manifest_for_ai,
)
from manim_snippets import (
    list_snippets, get_snippet, render_snippet,
    manifest_for_ai as snippets_manifest_for_ai, CATEGORIES,
)
from manim_compiler import compile_video, parse_intent
from fabrica import config as fabrica_config, render
from fabrica.web import bp as fabrica_bp

SCENE_RE = re.compile(r"class\s+([A-Za-z_]\w*)\s*\(\s*Scene\s*\)\s*:")
QUALITIES = ("l", "m", "h")


def _run_manim(code: str, scene: str, quality: str):
    """Executa Manim em diretório isolado e retorna (success, payload, status_code)."""
    if quality not in QUALITIES:
        quality = "l"

    job_id = uuid.uuid4().hex[:12]
    work_dir = RENDERS_DIR / job_id
    try:
        # O código vem do usuário: roda em container sem rede nem acesso ao servidor.
        r = render.renderizar(work_dir, code, quality, "video", classe=scene, prazo=180)
        if not r["ok"]:
            log = "\n".join([r["erro"], *r.get("onde", [])])
            return False, {"error": "Falha ao renderizar Manim.", "log": log}, 500
        public_name = f"{job_id}.mp4"
        shutil.copy(work_dir / "video.mp4", RENDERS_DIR / public_name)
        return True, {"video_url": f"/renders/{public_name}", "scene": scene}, 200
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


APP_DIR = Path(__file__).parent.resolve()
RENDERS_DIR = APP_DIR / "renders"
RENDERS_DIR.mkdir(exist_ok=True)

app = Flask(__name__, static_folder="static", template_folder="templates")
app.register_blueprint(fabrica_bp)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/templates")
def api_templates():
    return jsonify({"templates": get_template_meta()})


@app.route("/api/templates/manifest", methods=["GET"])
def api_templates_manifest():
    """Manifesto completo de templates otimizado para consumo por IA."""
    return jsonify(templates_manifest_for_ai())


@app.route("/api/templates/<template_id>", methods=["GET"])
def api_template_detail(template_id):
    """Detalhe de um template incluindo flow, defaults e código de exemplo."""
    try:
        return jsonify(get_template_detail(template_id))
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


@app.route("/api/ai/manifest", methods=["GET"])
def api_ai_manifest():
    """
    Manifesto unificado para IA: descreve a ferramenta inteira (templates +
    snippets + endpoints). Uma IA consegue, com uma única chamada, entender
    como integrar e gerar novas soluções.
    """
    tm = templates_manifest_for_ai()
    sm = snippets_manifest_for_ai()
    return jsonify({
        "tool": "Manim Studio",
        "summary": (
            "Ferramenta para gerar vídeos matemáticos animados com Manim. "
            "Oferece templates de fluxo (esqueletos de cena) e snippets "
            "(blocos reutilizáveis). Uma IA pode preencher templates, "
            "compor cenas próprias com snippets, ou enviar código Manim "
            "completo para renderização."
        ),
        "language": "pt-BR",
        "manim_version": "0.20.1",
        "workflows": {
            "fast": "1) GET /api/ai/manifest. 2) Escolher template. 3) POST /api/render com {template_id, params, quality}.",
            "compose": "1) GET /api/snippets/manifest. 2) Montar Scene combinando snippets + LaTeX próprio. 3) POST /api/render-code com {code}.",
            "preview": "Use POST /api/generate para inspecionar o código antes de renderizar.",
        },
        "templates": tm,
        "snippets": sm,
    })


@app.route("/api/generate", methods=["POST"])
def api_generate():
    data = request.get_json(force=True)
    template_id = data.get("template_id")
    params = data.get("params", {})
    try:
        code = generate_code(template_id, params)
        return jsonify({"code": code, "scene": get_scene_class(template_id)})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/render", methods=["POST"])
def api_render():
    """Renderiza a partir de um template + parâmetros."""
    data = request.get_json(force=True)
    template_id = data.get("template_id")
    params = data.get("params", {})
    quality = data.get("quality", "l")
    try:
        code = generate_code(template_id, params)
        scene = get_scene_class(template_id)
    except Exception as e:
        return jsonify({"error": str(e)}), 400

    ok, payload, status = _run_manim(code, scene, quality)
    if ok:
        payload["code"] = code
    return jsonify(payload), status


@app.route("/api/render-code", methods=["POST"])
def api_render_code():
    """Renderiza qualquer código Manim editado pelo usuário."""
    data = request.get_json(force=True)
    code = data.get("code", "")
    quality = data.get("quality", "l")
    scene_override = data.get("scene")

    if not code.strip():
        return jsonify({"error": "Código vazio."}), 400
    if len(code) > 200_000:
        return jsonify({"error": "Código muito grande (>200KB)."}), 413

    # Detecta a classe Scene no código
    scenes = SCENE_RE.findall(code)
    if scene_override and scene_override in scenes:
        scene = scene_override
    elif scenes:
        scene = scenes[0]
    else:
        return jsonify({"error": "Nenhuma classe Scene encontrada. Certifique-se de ter algo como: class MinhaCena(Scene):"}), 400

    ok, payload, status = _run_manim(code, scene, quality)
    if ok:
        payload["scenes"] = scenes
    return jsonify(payload), status


@app.route("/api/snippets", methods=["GET"])
def api_snippets_list():
    """Lista todos os snippets disponíveis com metadados (sem o código completo)."""
    return jsonify({
        "categories": CATEGORIES,
        "snippets": list_snippets(),
    })


@app.route("/api/snippets/manifest", methods=["GET"])
def api_snippets_manifest():
    """Manifesto completo otimizado para consumo por IA."""
    return jsonify(snippets_manifest_for_ai())


@app.route("/api/snippets/<snippet_id>", methods=["GET"])
def api_snippets_detail(snippet_id):
    try:
        return jsonify(get_snippet(snippet_id))
    except ValueError as e:
        return jsonify({"error": str(e)}), 404


@app.route("/api/snippets/<snippet_id>/render", methods=["POST"])
def api_snippets_render(snippet_id):
    """Renderiza o código do snippet com os parâmetros recebidos."""
    try:
        get_snippet(snippet_id)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404

    data = request.get_json(silent=True)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        return jsonify({"error": "Body deve ser um objeto JSON."}), 400
    params = data.get("params", {})
    if not isinstance(params, dict):
        return jsonify({"error": "'params' deve ser um objeto."}), 400
    try:
        return jsonify(render_snippet(snippet_id, params))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/renders/<path:filename>")
def serve_render(filename):
    return send_from_directory(RENDERS_DIR, filename)


# ---------- Manim Compiler API ----------
@app.route("/api/compiler/parse", methods=["POST"])
def api_compiler_parse():
    """Analisa linguagem natural e retorna template_id + params."""
    data = request.get_json(force=True)
    prompt = data.get("prompt", "")
    if not prompt:
        return jsonify({"error": "Campo 'prompt' é obrigatório."}), 400
    template_id, params = parse_intent(prompt)
    return jsonify({"template_id": template_id, "params": params})


@app.route("/api/compiler/generate", methods=["POST"])
def api_compiler_generate():
    """Gera código Manim a partir de linguagem natural."""
    data = request.get_json(force=True)
    prompt = data.get("prompt", "")
    if not prompt:
        return jsonify({"error": "Campo 'prompt' é obrigatório."}), 400
    code = compile_video(prompt)
    template_id, params = parse_intent(prompt)
    return jsonify({"code": code, "template_id": template_id, "params": params})


@app.route("/api/compiler/render", methods=["POST"])
def api_compiler_render():
    """Gera e renderiza código Manim a partir de linguagem natural."""
    data = request.get_json(force=True)
    prompt = data.get("prompt", "")
    quality = data.get("quality", "l")
    if not prompt:
        return jsonify({"error": "Campo 'prompt' é obrigatório."}), 400
    code = compile_video(prompt, render=False)
    template_id, params = parse_intent(prompt)
    scene = get_scene_class(template_id)
    ok, payload, status = _run_manim(code, scene, quality)
    if ok:
        payload["code"] = code
        payload["template_id"] = template_id
        payload["params"] = params
    return jsonify(payload), status


@app.route("/api/compiler/export", methods=["POST"])
def api_compiler_export():
    """Exporta código Manim gerado para arquivo .py."""
    data = request.get_json(force=True)
    prompt = data.get("prompt", "")
    filename = data.get("filename", "scene.py")
    if not prompt:
        return jsonify({"error": "Campo 'prompt' é obrigatório."}), 400
    # Só o nome do arquivo, sempre .py e sempre na pasta de exportação.
    nome = Path(str(filename)).name
    if not re.fullmatch(r"[\w-][\w.-]*\.py", nome):
        return jsonify({"error": "Nome de arquivo inválido; use algo como cena.py."}), 400
    code = compile_video(prompt)
    pasta = fabrica_config.DADOS / "exportados"
    pasta.mkdir(parents=True, exist_ok=True)
    filepath = pasta / nome
    filepath.write_text(code, encoding="utf-8")
    return jsonify({"file": str(filepath), "code": code})


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    if host not in ("127.0.0.1", "localhost") and not fabrica_config.TOKEN:
        raise SystemExit("Defina FABRICA_TOKEN para abrir o servidor fora desta máquina.")
    app.run(host=host, port=int(os.environ.get("PORT", 5000)), debug=False)
