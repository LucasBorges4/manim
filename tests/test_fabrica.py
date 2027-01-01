"""Testes sem rede e sem Docker: a IA e o render são simulados."""
import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

os.environ["FABRICA_DADOS"] = tempfile.mkdtemp()
os.environ["OPENROUTER_API_KEY"] = "teste"

from fabrica import banco, config, ferramentas, mcp, openrouter, pipeline, render  # noqa: E402
from fabrica.validador import validar  # noqa: E402

BOA = '''from manim import *
from fabrica_cena import CenaNarrada
class Cena(CenaNarrada):
    def construct(self):
        self.fala(0)
        self.play(Write(MathTex(r"\\frac{1}{2}")))
'''


def msg(nome, **args):
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": "1", "type": "function", "function": {"name": nome, "arguments": json.dumps(args)}}]}


def roteiro(palavras=46, **fala):
    f = {"texto": " ".join(["palavra"] * (palavras // 2)), "na_tela": "x", "formula": "", **fala}
    return {"titulo": "T", "cenas": [{"titulo": "A", "objetivo": "b", "visual": "c", "falas": [f, dict(f)]}]}


class Base(unittest.TestCase):
    def setUp(self):
        p = tempfile.TemporaryDirectory()
        self.addCleanup(p.cleanup)
        m = mock.patch.object(config, "DADOS", Path(p.name))
        m.start()
        self.addCleanup(m.stop)
        openrouter._castigo.clear()
        openrouter._cache.clear()


class Validador(unittest.TestCase):
    def test_aceita_codigo_bom(self):
        self.assertEqual(validar(BOA, 1), [])

    def test_recusa(self):
        for ruim, trecho in [
            ("class Cena(", "sintaxe"),
            (BOA.replace("CenaNarrada):", "Scene):"), "herdar"),
            ("import os\n" + BOA, "import de 'os'"),
            (BOA + "        open('x')\n", "'open'"),
            (BOA + "        ImageMobject('x.png')\n", "arquivo externo"),
            (BOA + "        MathTex(r'área')\n", "acento"),
            (BOA + "        MathTex('\\frac{1}{2}')\n", "controle"),
        ]:
            with self.subTest(trecho):
                self.assertIn(trecho, " ".join(validar(ruim, 1)))

    def test_cobra_falas(self):
        self.assertIn("[1]", " ".join(validar(BOA, 2)))
        self.assertEqual(validar(BOA.replace("fala(0)", "fala(i)"), 2), [])


class OpenRouter(Base):
    VIVOS = [{"id": m, "contexto": 1, "ferramentas": True, "imagem": True} for m in ("a/a:free", "b/b:free")]

    def chamar(self, *respostas, modelos=("a/a:free", "b/b:free"), **k):
        pedidos = []

        def http(caminho, corpo=None, prazo=0):
            pedidos.append(corpo["model"])
            r = respostas[len(pedidos) - 1]
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch.object(openrouter, "_http", http), mock.patch.object(openrouter, "_conferir_cota"), \
                mock.patch.object(openrouter, "modelos_gratuitos", lambda: self.VIVOS), \
                mock.patch.dict(config.MODELOS, codigo=list(modelos)), mock.patch.object(time, "sleep"):
            return openrouter.conversar("codigo", [], **k), pedidos

    @staticmethod
    def ok(**m):
        return {"choices": [{"message": {"content": "oi", **m}, "finish_reason": "stop"}]}

    @staticmethod
    def http_erro(cod, corpo=b"{}"):
        return urllib.error.HTTPError("u", cod, "x", {}, io.BytesIO(corpo))

    def test_troca_de_modelo(self):
        (m, modelo), pedidos = self.chamar(self.http_erro(429), self.ok())
        self.assertEqual((modelo, pedidos), ("b/b:free", ["a/a:free", "b/b:free"]))
        uso = banco.sql("SELECT ok FROM chamadas ORDER BY rowid")
        self.assertEqual([u["ok"] for u in uso], [0, 1])

    def test_resposta_vazia_ou_cortada_troca(self):
        cortada = self.ok()
        cortada["choices"][0]["finish_reason"] = "length"
        for ruim in (self.ok(content=""), cortada, {"error": {"message": "x"}}, {"choices": []}):
            openrouter._castigo.clear()
            self.assertEqual(self.chamar(ruim, self.ok())[0][1], "b/b:free")

    def test_nunca_usa_modelo_pago(self):
        self.assertEqual(self.chamar(self.ok(), modelos=("caro/modelo", "b/b:free"))[1], ["b/b:free"])

    def test_revisor_diferente_do_autor(self):
        self.assertEqual(self.chamar(self.ok(), evitar="a/a:free")[1], ["b/b:free"])

    def test_limite_diario(self):
        with self.assertRaises(openrouter.CotaEsgotada) as c:
            self.chamar(self.http_erro(429, b"free-models-per-day"))
        self.assertGreater(c.exception.retomar_apos, time.time())

    def test_todos_falham(self):
        with self.assertRaises(openrouter.SemModelo):
            self.chamar(*[self.http_erro(503)] * 9)


class Roteiro(Base):
    def test_regras(self):
        self.assertEqual(pipeline.problemas_do_roteiro(roteiro(), 20), [])
        self.assertIn("palavras", pipeline.problemas_do_roteiro(roteiro(10), 20)[0])
        self.assertIn("por extenso", pipeline.problemas_do_roteiro(roteiro(texto="x² = 4"), 20)[0])
        for lixo in ({}, {"titulo": "a", "cenas": [None]}, {"titulo": "a", "cenas": [{"titulo": "x"}]}, roteiro(texto=None)):
            self.assertTrue(pipeline.problemas_do_roteiro(lixo, 20))

    def test_corrige_apos_parecer(self):
        respostas = [msg("entregar_roteiro", **roteiro()), msg("entregar_parecer", correto=False, erros=["2+2=5"]),
                     msg("entregar_roteiro", **roteiro()), msg("entregar_parecer", correto=True, erros=[])]
        vid = banco.criar_video("t", "p", 20, "l")
        with mock.patch.object(openrouter, "conversar", side_effect=[(r, "m") for r in respostas]) as c:
            pipeline.roteirizar(banco.video(vid))
        self.assertIn("2+2=5", c.call_args_list[2].args[1][-1]["content"])
        self.assertEqual(len(banco.cenas(vid)), 1)


class Producao(Base):
    def produzir(self, render_ok=None, visao=({"aprovado": True, "problemas": []},), codigo=BOA.replace("fala(0)", "fala(i)")):
        """Roda a linha inteira com IA e container simulados."""
        visoes, chamadas = list(visao), []

        def conversar(papel, msgs, *a, **k):
            chamadas.append(papel)
            return {"roteiro": lambda: msg("entregar_roteiro", **roteiro()),
                    "parecer": lambda: msg("entregar_parecer", correto=True, erros=[]),
                    "codigo": lambda: msg("renderizar_cena", codigo=codigo),
                    "visao": lambda: msg("entregar_revisao", **(visoes.pop(0) if len(visoes) > 1 else visoes[0]))}[papel](), "m"

        def rodar(pasta, *cmd, **k):
            if "narrar" in cmd[1]:
                (pasta / "falas.json").write_text('[{"texto":"a","inicio":0,"fim":3},{"texto":"b","inicio":3,"fim":6}]')
                (pasta / "narracao.wav").write_bytes(b"x")
            else:
                (pasta / "video.mp4").write_bytes(b"x")
            return 0, '{"duracao": 20.0}'

        def renderizar(pasta, codigo, q="l", saida="rascunho", **k):
            r = (render_ok or (lambda c: {"ok": True, "duracao": 6, "problemas": [], "atrasos": []}))(codigo)
            if r["ok"]:
                (pasta / f"{saida}.mp4").write_bytes(b"x")
                (pasta / f"{saida}.png").write_bytes(b"x")
            return r
        vid = self.vid = getattr(self, "vid", None) or banco.criar_video("t", "p", 20, "l")
        self.assertEqual(banco.proximo(), vid)
        with mock.patch.object(openrouter, "conversar", conversar), mock.patch.object(render, "rodar", rodar), \
                mock.patch.object(render, "renderizar", renderizar):
            pipeline.produzir(vid)
        return ferramentas.status_video(vid), chamadas

    def test_caminho_feliz_e_refazer(self):
        s, _ = self.produzir()
        self.assertEqual((s["estado"], s["cenas"][0]["origem"], s["erro"]), ("pronto", "ia", ""))
        ferramentas.regerar_cena(self.vid, 1, "mais devagar")
        s, chamadas = self.produzir()
        self.assertEqual((s["estado"], chamadas), ("pronto", ["codigo", "visao"]))  # roteiro não é refeito

    def test_revisor_reprova_e_depois_aceita(self):
        s, chamadas = self.produzir(visao=({"aprovado": False, "problemas": ["rótulo errado"]}, {"aprovado": True, "problemas": []}))
        self.assertEqual((s["cenas"][0]["renders"], s["cenas"][0]["avisos"], chamadas.count("visao")), (2, [], 2))

    def test_problema_persistente_vira_aviso(self):
        s, _ = self.produzir(visao=({"aprovado": False, "problemas": ["rótulo errado"]},))
        self.assertEqual((s["estado"], s["cenas"][0]["avisos"]), ("pronto", ["rótulo errado"]))

    def test_usa_reserva(self):
        s, _ = self.produzir(lambda c: {"ok": "ITENS" in c, "erro": "x", "duracao": 6})
        self.assertEqual((s["estado"], s["cenas"][0]["origem"]), ("pronto", "reserva"))
        self.assertEqual(validar(ferramentas.ver_cena(self.vid, 1)["codigo"], 2), [])

    def test_cota_pausa_e_volta(self):
        vid = banco.criar_video("t", "p", 20, "l")
        banco.proximo()
        with mock.patch.object(openrouter, "conversar", side_effect=openrouter.CotaEsgotada("fim", time.time() + 99)):
            pipeline.produzir(vid)
        self.assertEqual(banco.video(vid)["estado"], "pausado")
        self.assertIsNone(banco.proximo())
        banco.mudar_video(vid, retomar_apos=0)
        self.assertEqual(banco.proximo(), vid)

    def test_cancelamento(self):
        vid = banco.criar_video("t", "p", 20, "l")
        banco.proximo()

        def conversar(papel, *a, **k):
            if papel == "parecer":
                ferramentas.cancelar_video(vid)
                return msg("entregar_parecer", correto=True, erros=[]), "m"
            return msg("entregar_roteiro", **roteiro()), "m"
        with mock.patch.object(openrouter, "conversar", conversar):
            pipeline.produzir(vid)
        self.assertEqual(banco.video(vid)["estado"], "cancelado")


class Ferramentas(Base):
    def test_argumentos(self):
        for nome, args in [("nada", {}), ("criar_video", {}), ("criar_video", {"tema": "x", "duracao": "9"}),
                           ("criar_video", {"tema": "x", "duracao": 5}), ("criar_video", {"tema": "x", "y": 1}),
                           ("criar_video", {"tema": "x", "qualidade": "z"}), ("status_video", {"id": "../x"}),
                           ("ver_documentacao", {"simbolo": "a b"})]:
            with self.subTest(nome, args=args), self.assertRaises(ValueError):
                ferramentas.executar(nome, args)

    def test_acervo(self):
        self.assertIn("plot", ferramentas.buscar_exemplos("gráfico de função")["exemplos"][0]["codigo"])

    def test_apagar(self):
        vid = ferramentas.criar_video("x")["id"]
        with self.assertRaises(ValueError):
            ferramentas.apagar_video(vid, "sim")
        ferramentas.apagar_video(vid, vid)
        self.assertEqual(ferramentas.listar_videos()["videos"], [])

    def test_recusa_link_do_container(self):
        os.symlink("/etc/passwd", config.DADOS / "video.mp4")
        self.assertIsNone(render.arquivo_seguro(config.DADOS, "video.mp4"))

    def test_mcp(self):
        pedidos = [{"id": 1, "method": "initialize", "params": {}}, {"method": "notifications/initialized"},
                   {"id": 2, "method": "tools/list"}, {"id": 3, "method": "x"},
                   {"id": 4, "method": "tools/call", "params": {"name": "criar_video", "arguments": {"tema": "x"}}},
                   {"id": 5, "method": "tools/call", "params": {"name": "criar_video"}}]
        saida = io.StringIO()
        mcp.servir(io.StringIO("\n".join(map(json.dumps, pedidos))), saida)
        r = {x["id"]: x for x in map(json.loads, saida.getvalue().splitlines())}
        self.assertEqual(sorted(r), [1, 2, 3, 4, 5])
        self.assertEqual(len(r[2]["result"]["tools"]), len(ferramentas.REGISTRO))
        self.assertEqual((r[4]["result"]["isError"], r[5]["result"]["isError"], r[3]["error"]["code"]), (False, True, -32601))


class Web(Base):
    def setUp(self):
        super().setUp()
        import app
        self.c = app.app.test_client()

    def test_api(self):
        r = self.c.post("/api/fabrica/ferramentas/criar_video", json={"tema": "x"})
        vid = r.json["id"]
        self.assertEqual(self.c.post("/api/fabrica/ferramentas/criar_video", data={"tema": "x"}).status_code, 400)
        self.assertEqual(self.c.get(f"/fabrica/arquivos/{vid}/cena.py").status_code, 404)
        pasta = config.DADOS / "videos" / vid
        pasta.mkdir(parents=True)
        (pasta / "video.mp4").write_bytes(b"abc")
        self.assertEqual(self.c.get(f"/fabrica/arquivos/{vid}/video.mp4").data, b"abc")
        self.assertEqual(self.c.get("/fabrica").status_code, 200)

    def test_token(self):
        with mock.patch.object(config, "TOKEN", "segredo"):
            self.assertEqual(self.c.get("/api/templates").status_code, 401)
            self.assertEqual(self.c.post("/api/fabrica/entrar", json={"token": "não"}).status_code, 401)
            self.assertEqual(self.c.post("/api/fabrica/entrar", json={"token": "segredo"}).status_code, 200)
            self.assertEqual(self.c.get("/api/templates").status_code, 200)

    def test_rotas_corrigidas(self):
        self.assertEqual(self.c.get("/api/snippets/manifest").status_code, 200)
        r = self.c.post("/api/compiler/export", json={"prompt": "pitágoras", "filename": "../../fora.py"})
        self.assertEqual(Path(r.json["file"]), config.DADOS / "exportados" / "fora.py")
        self.assertEqual(self.c.post("/api/compiler/export", json={"prompt": "x", "filename": ".bashrc"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
