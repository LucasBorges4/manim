# Projetos parecidos e skills (janeiro de 2027)

## Projetos

| Projeto | Estrelas | O que faz | O que aproveitamos da ideia |
|---|---|---|---|
| [Code2Video](https://github.com/showlab/Code2Video) | 2.709 | Planejador, programador e crítico visual ([artigo](https://arxiv.org/abs/2510.01174)) | separar os papéis e ter um crítico que olha a imagem |
| [TheoremExplainAgent](https://github.com/TIGER-AI-Lab/TheoremExplainAgent) | 1.534 | Explica teoremas em vídeos longos ([artigo](https://arxiv.org/abs/2502.19400)) | planejar antes de programar; os autores relatam que sobreposição e desalinhamento são frequentes, por isso medimos o layout |
| [manim-voiceover](https://github.com/ManimCommunity/manim-voiceover) | 337 | Narração dentro da cena Manim | animação guiada pela voz |
| [manim-mcp](https://github.com/paulnegz/manim-mcp) | 23 | Texto para vídeo por CLI e MCP (usa ManimGL) | expor tudo por MCP |
| [text2manim](https://github.com/KinjiKawaguchi/text2manim) | 3 | CLI, biblioteca e servidor, com isolamento e autocorreção | render isolado |
| [manim-video-agent](https://github.com/evlo-malik/manim-video-agent) | 0 | OpenRouter, revisão visual e cenas paralelas; voz paga (Inworld) | cenas independentes, refeitas uma a uma |
| [EduMotion AI](https://github.com/Ankitchopradk/Automated_educational_video_generator) | 1 | OpenRouter, Kokoro TTS e FFmpeg por MCP | o mais próximo daqui; documentado para Windows |

Nenhum código desses projetos foi copiado. Não encontramos um que juntasse só modelos gratuitos, voz brasileira local, render isolado em ARM e fila retomável. As descrições vêm dos READMEs e resumos; não executamos esses projetos.

## Skills

| Skill | Estrelas | Quando usar |
|---|---|---|
| [manimce-best-practices](https://github.com/adithya-s-k/manim_skill) | 1.490 | **Primeira escolha** para editar cenas à mão com o Claude Code: regras por assunto e exemplos do Manim CE |
| [Yusuke710/manim-skill](https://github.com/Yusuke710/manim-skill) | 257 | fazer um vídeo avulso de ponta a ponta com um agente |
| [awesome-skills/manim-skill](https://github.com/awesome-skills/manim-skill) | 33 | direção visual e novidades do Manim 0.22, a versão usada aqui |

```bash
npx skills add adithya-s-k/manim_skill/skills/manimce-best-practices
```

São MIT, mas de terceiros: leia antes de instalar. A fábrica não depende delas. O guia que os modelos gratuitos recebem é `fabrica/guias/manim.md`, curto e escrito a partir das falhas que observamos.

## Modelos gratuitos testados

Mesma tarefa para todos: demonstrar Pitágoras no triângulo 3-4-5, uma tentativa cada.

| Modelo | Tempo | Resultado |
|---|---|---|
| `particle-ai/particle-1` | 191 s | único com a figura correta |
| `nvidia/nemotron-3.5-super-vl` | 35 s | rodou, mas trocou o 9 pelo 16 e cortou uma forma |
| `nvidia/nemotron-3-ultra-550b` | 16 s | rodou, mas desenhou o quadrado da hipotenusa no lugar errado |
| `prime-intellect/intellect-4` | 103 s | erro de execução |
| `nvidia/nemotron-3.5-lightning` | 27 s | erro de sintaxe |
| `recursive/flint-v1.1` | 475 s | estourou o limite sem responder |
| `z-ai/glm-5.3`, `google/gemma-4-31b`, `google/gemma-4-26b`, `liquid/lfm-3-1.7b` | – | limitados no momento (erro 429) |

É uma amostra pequena; `listar_modelos` mostra o desempenho acumulado na sua fábrica.

Limites: a API informou 1.000 chamadas gratuitas por dia para a chave usada. [Outras fontes](https://www.truefoundry.com/blog/openrouter-rate-limits-your-free-tier-depends-on-what-youve-already-paid) citam 50 por dia para contas sem créditos comprados e 20 por minuto. `cota_do_dia` mostra o valor real da sua chave.
