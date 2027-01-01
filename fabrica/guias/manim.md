# Regras da cena

## Estrutura obrigatória
```python
from manim import *
from fabrica_cena import CenaNarrada

class Cena(CenaNarrada):
    def construct(self):
        titulo = Text("Área do círculo", font_size=36).to_edge(UP, buff=0.4)
        self.fala(0)                      # espera a fala 0 começar
        self.play(Write(titulo), run_time=1)
        circulo = Circle(radius=1.5, color=BLUE, fill_opacity=0.2).shift(LEFT * 3)
        self.play(Create(circulo), run_time=1.5)
        self.fala(1)                      # espera a fala 1 começar
        formula = MathTex(r"A = \pi r^2", font_size=48).shift(RIGHT * 3)
        self.play(Write(formula), run_time=1.5)
```
- Chame `self.fala(i)` uma vez por fala, na ordem; os `play` seguintes ilustram aquela fala e devem caber na duração dela. Não use `self.wait` longo: a sincronia já cuida disso.
- Não escreva a narração na tela; ela vira legenda.
- Último `play` antes do fim da última fala; não apague tudo no final.

## Quadro e espaço
- Quadro: x de -7,1 a 7,1; y de -4 a 4. Mantenha tudo em |x| ≤ 6,5 e |y| ≤ 3,5.
- Título na faixa do topo (y > 2,8). Conteúdo entre -3,2 e 2,5. Divida em coluna da esquerda (desenho) e da direita (fórmulas).
- Monte o desenho inteiro num VGroup e ajuste: `g.scale_to_fit_height(4.8)`; `g.move_to(LEFT*3 + DOWN*0.3)`. Faça isso ANTES de criar rótulos ou tirar coordenadas.
- Use o espaço: o desenho principal deve ter pelo menos 4,5 de altura ou 6 de largura. Sem nada à direita, centralize-o.
- Posicione por relação (`next_to`, `arrange`, `align_to`), não por coordenada solta. Textos nunca se sobrepõem, e nenhuma curva, reta ou eixo atravessa um texto: afaste o rótulo para a área vazia.
- Antes de mostrar algo no mesmo lugar, remova o anterior (`FadeOut` ou `ReplacementTransform`).
- No máximo 6 elementos de texto ao mesmo tempo; `font_size` entre 26 e 48.

## Geometria correta
- Calcule pontos com numpy, não a olho. Pontos têm 3 coordenadas: `np.array([x, y, 0])`.
- Quadrado sobre o lado PQ de um triângulo com terceiro vértice R: `from fabrica_cena import quadrado_externo`; `quadrado_externo(P, Q, R, color=BLUE, fill_opacity=0.3)`.
- Reta em gráfico (secante, tangente, função afim): `from fabrica_cena import reta`; `reta(axes, x0, y0, m, [xa, xb], color=RED)` passa por (x0, y0) com inclinação m. Nunca calcule as pontas à mão.
- Rótulo de um lado: ponto médio deslocado para FORA da figura.
- Confira que cada número está junto do objeto certo (área 9 no quadrado de lado 3).
- Em gráficos, use `axes.c2p(x, y)` para posicionar e `axes.plot(lambda x: ..., x_range=[a, b])`; limite o domínio para a curva não sair dos eixos.

## Texto e LaTeX
- Português com acentos: `Text("...")`. Fórmulas: `MathTex(r"...")`, sempre com `r`.
- Em `MathTex`, palavra com acento só dentro de `\text{...}`.
- Para colorir parte da fórmula, separe em argumentos: `MathTex("a^2", "+", "b^2")` e use o índice.

## Erros comuns nesta versão (Manim CE 0.22)
- Não existem: `ShowCreation` (use `Create`), `TextMobject`, `TexMobject`, `GraphScene`, `get_graph` (use `plot`), `FadeInFrom`.
- `self.camera.frame` só em `class Cena(CenaNarrada, MovingCameraScene)`.
- `obj.animate` vai dentro de `self.play`; não misture `obj.animate` e `FadeOut(obj)` no mesmo `play`.
- Na dúvida sobre um nome ou parâmetro, chame `ver_documentacao`.

## O que faz um bom vídeo
- Mostre a ideia acontecendo (crescer, mover, transformar, comparar), em vez de só escrever frases.
- Uma ideia por fala; cor consistente para o mesmo objeto do início ao fim.
