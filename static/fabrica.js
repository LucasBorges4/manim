const $ = s => document.querySelector(s);
const NOMES = {na_fila: 'Na fila', produzindo: 'Produzindo', pausado: 'Pausado', pronto: 'Pronto', falhou: 'Falhou', cancelado: 'Cancelado'};
let atual = location.hash.slice(1), ultimo = '';

async function chamar(nome, args = {}) {
  for (;;) {
    const r = await fetch('/api/fabrica/ferramentas' + (nome ? '/' + nome : ''), nome ? {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(args)} : {});
    if (r.status === 401) {
      const token = prompt('Token de acesso da fábrica:');
      if (!token) throw Error('Informe o token para usar a fábrica.');
      await fetch('/api/fabrica/entrar', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({token})});
      continue;
    }
    const d = await r.json();
    if (!r.ok) throw Error(d.error);
    return d;
  }
}
function el(tag, props = {}, ...filhos) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...filhos.filter(f => f != null));
  return e;
}
const acao = (rotulo, f) => el('button', {type: 'button', textContent: rotulo, onclick: async ev => {
  ev.target.disabled = true;
  try { await f(); await atualizar(); } catch (e) { $('#erro').textContent = e.message; }
  ev.target.disabled = false;
}});

function mostrar(v) {
  const base = `/fabrica/arquivos/${v.id}/`, partes = [el('h2', {textContent: v.titulo || v.tema})];
  partes.push(el('p', {className: v.estado, textContent: NOMES[v.estado] + (v.estado === 'produzindo' && v.etapa ? `: ${v.etapa}` : '')
    + (v.duracao_final ? ` · ${Math.round(v.duracao_final)} s` : '')}));
  if (v.erro) partes.push(el('p', {className: 'erro', textContent: v.erro}));
  if (v.estado === 'pausado') partes.push(el('p', {textContent: 'Continua sozinho em ' + new Date(v.retomar_apos * 1000).toLocaleString('pt-BR')}));
  if (v.arquivo) {
    const versao = '?v=' + v.atualizado;
    partes.push(el('video', {controls: true, preload: 'metadata', src: base + 'video.mp4' + versao},
      el('track', {kind: 'subtitles', srclang: 'pt', label: 'Português', src: base + 'video.vtt' + versao})));
  }
  const botoes = el('div', {className: 'acoes'});
  if (v.arquivo) botoes.append(el('a', {href: base + 'video.mp4?baixar', textContent: 'Baixar MP4'}), el('a', {href: base + 'video.srt?baixar', textContent: 'Baixar legenda'}));
  if (['pausado', 'falhou', 'cancelado'].includes(v.estado)) botoes.append(acao('Retomar', () => chamar('retomar_video', {id: v.id})));
  if (['na_fila', 'produzindo', 'pausado'].includes(v.estado)) botoes.append(acao('Cancelar', () => chamar('cancelar_video', {id: v.id})));
  partes.push(botoes);
  for (const a of v.avisos) partes.push(el('p', {className: 'erro', textContent: a}));
  if (v.cenas.length) partes.push(el('h3', {textContent: 'Cenas'}), el('ol', {}, ...v.cenas.map(c => el('li', {},
    el('div', {className: 'topo'}, el('span', {textContent: `${c.n}. ${c.titulo}`}),
      ['pronto', 'falhou', 'cancelado'].includes(v.estado) ? acao('Refazer', async () => {
        const pedido = prompt(`O que mudar na cena ${c.n}? (pode deixar vazio)`);
        if (pedido !== null) await chamar('regerar_cena', {id: v.id, cena: c.n, pedido});
      }) : null),
    el('small', {textContent: (c.estado === 'pronta' ? 'Pronta' : 'Em produção') + ` · ${c.renders} tentativa(s)` + (c.origem === 'reserva' ? ' · versão simples' : '')}),
    ...c.avisos.map(a => el('p', {className: 'erro', textContent: a}))))));
  partes.push(el('h3', {textContent: 'Andamento'}), el('ol', {}, ...v.eventos.map(e => el('li', {},
    el('small', {textContent: new Date(e.quando * 1000).toLocaleTimeString('pt-BR') + ' '}), e.texto))));
  $('#detalhe').replaceChildren(...partes);
}

async function atualizar() {
  const [{videos}, info, cota] = await Promise.all([chamar('listar_videos'), chamar(), chamar('cota_do_dia').catch(() => null)]);
  $('#resumo').textContent = (info.trabalhador_ativo ? 'Produção ligada' : 'Produção parada: rode "python -m fabrica trabalhar"')
    + (cota?.restantes != null ? ` · ${cota.restantes} chamadas gratuitas restantes hoje` : '');
  $('#lista').replaceChildren(...videos.map(v => {
    const b = el('button', {type: 'button', onclick: () => { atual = location.hash = v.id; ultimo = ''; atualizar(); }},
      el('span', {textContent: v.titulo || v.tema}), el('small', {className: v.estado, textContent: NOMES[v.estado]}));
    b.setAttribute('aria-current', v.id === atual);
    return el('li', {}, b);
  }));
  if (atual) {
    const v = await chamar('status_video', {id: atual}), marca = JSON.stringify(v);
    if (marca !== ultimo) { ultimo = marca; mostrar(v); }  // não recria o player à toa
  }
}
$('#novo').onsubmit = async ev => {
  ev.preventDefault();
  const d = Object.fromEntries(new FormData(ev.target));
  $('#erro').textContent = '';
  try {
    atual = location.hash = (await chamar('criar_video', {...d, duracao: +d.duracao})).id;
    ev.target.tema.value = '';
    await atualizar();
  } catch (e) { $('#erro').textContent = e.message; }
};
(async function ciclo() {
  try { await atualizar(); } catch (e) { $('#resumo').textContent = e.message; }
  setTimeout(ciclo, 5000);
})();
