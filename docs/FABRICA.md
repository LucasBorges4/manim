# Fábrica de vídeos

Transforma um tema em um vídeo MP4 narrado em português, com legenda, usando só modelos gratuitos do OpenRouter.

```
tema → roteiro → parecer técnico → narração → código Manim ⇄ render + auditoria + revisor visual → render final → montagem
```

| Etapa | O que acontece |
|---|---|
| Roteiro | Um modelo escreve cenas e falas; outro refaz as contas e devolve os erros para correção. |
| Narração | Piper, voz brasileira "faber", roda no próprio servidor. Vem antes da animação, que assim recebe os tempos reais das falas. |
| Cena | O modelo programa por ferramentas e recebe de volta erros do código, problemas de layout medidos (texto fora do quadro, sobreposto ou atravessado por linha, forma cortada, tela vazia), atraso em relação à fala e a opinião de um modelo que enxerga os quadros. |
| Reserva | Se nenhuma versão rodar, entra uma cena simples com os pontos principais. O vídeo sai, e a cena fica marcada como "versão simples". |
| Montagem | ffmpeg junta vídeo, voz com volume normalizado e legendas (`.srt`, `.vtt` e embutida). |

Tudo fica em SQLite (`dados/fabrica.db`) e arquivos (`dados/videos/<id>/`). Uma queda, falta de cota ou cancelamento não perde o que já foi feito.

## Começar

Precisa de Docker, Python 3.11+ e Flask (`pip install flask`). O Manim, o LaTeX e o ffmpeg ficam dentro da imagem; o `requirements.txt` só serve para rodar as cenas antigas fora dela.

```bash
export OPENROUTER_API_KEY=...        # crie com limite de gasto zero
python -m fabrica preparar           # constrói a imagem, uma vez
python -m fabrica criar_video "Por que a soma dos ângulos de um triângulo é 180 graus" --duracao 60
python -m fabrica trabalhar          # produz a fila; deixe rodando
python app.py                        # painel em http://127.0.0.1:5000/fabrica
```

## Ferramentas

As mesmas funções atendem à linha de comando (`python -m fabrica <nome>`), à API (`POST /api/fabrica/ferramentas/<nome>`) e ao MCP.

| Função | Uso |
|---|---|
| `criar_video`, `listar_videos`, `status_video`, `ver_cena` | produzir e acompanhar |
| `regerar_cena` | refazer uma cena com uma instrução, sem refazer o resto |
| `retomar_video`, `cancelar_video`, `apagar_video` | controlar a fila |
| `buscar_exemplos`, `ver_documentacao`, `renderizar_codigo` | apoio a quem escreve Manim |
| `listar_modelos`, `cota_do_dia` | modelos gratuitos, desempenho medido e cota |

Para operar pelo Claude Code, a partir desta pasta:

```bash
claude mcp add fabrica -- python -m fabrica mcp
```

Para criar uma ferramenta, decore uma função em `fabrica/ferramentas.py` com `@ferramenta(...)`; ela aparece nos três lugares.

## Configuração

| Variável | Padrão | Para quê |
|---|---|---|
| `FABRICA_MODELOS_ROTEIRO`, `_PARECER`, `_CODIGO`, `_VISAO` | ver `config.py` | ordem de modelos por função, separados por vírgula |
| `FABRICA_PARALELO` | 2 | cenas ao mesmo tempo (até 1,5 CPU e 2 GB cada) |
| `FABRICA_MAX_RENDERS` | 6 | tentativas por cena |
| `FABRICA_RESERVA_DIARIA` | 20 | chamadas que a fábrica deixa sobrando no dia |
| `FABRICA_DADOS` | `dados/` | onde guardar tudo |
| `FABRICA_TOKEN` | vazio | senha da API; obrigatória se `HOST` não for local |

## Limites conhecidos

- **Assista antes de publicar.** O revisor visual pega muitos erros, mas não todos. Num teste ele aprovou uma tangente que não tocava a curva; depois disso a revisão passou a exigir conferência item a item, e retas e quadrados têm funções prontas. Para consertar uma cena, use `regerar_cena` com a instrução.
- **O tempo varia.** Modelos gratuitos ficam congestionados (erro 429). A fábrica troca de modelo e espera; nos nossos testes, um vídeo de 40 a 55 s levou de 6 a 14 minutos.
- Se nenhum modelo com visão responder, a cena segue com o aviso "Cena sem revisão visual".

## Segurança

O código escrito pela IA roda em container descartável: sem rede, sem chaves, sistema só de leitura, com limite de memória, CPU e tempo. O validador existe para poupar renders, não para proteger. O cliente recusa modelos sem `:free`.

Modelos gratuitos podem guardar e usar o que recebem. Não coloque dados pessoais ou sigilosos no tema.

## Testes

```bash
python -m unittest tests.test_fabrica     # sem rede nem Docker
python -m unittest tests.test_container   # com a imagem real
```
