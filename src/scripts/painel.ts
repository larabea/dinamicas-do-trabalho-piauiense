// Painel principal: estado na URL, carregamento sob demanda e atualização
// coordenada entre mapa, gráficos e tabelas.
import { carregar, BASE, type Codigos, type Detalhe, type Expansao, type ItemExpansao, type Municipio, type Periodo, type SerieEstado } from './dados';
import { lerUrl, escreverUrl, padrao, type Estado, type Indicador } from './estado';
import { deslocar, esc, normalizar, num, pct, rotuloComp, rotuloCurto, rotuloJanela } from './formatos';
import { MapaCoropletico, construirEscala, type Valor, type Escala } from './mapa';
import * as G from './graficos';
import { baixarCsv } from './csv';

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const raiz = $('painel');

let municipios: Municipio[] = [];
const nomeMun = new Map<string, string>();
let terrNomes = new Map<string, string>();
let serie: SerieEstado | null = null;
let codigos: Codigos = { secoes: {}, divisoes: {}, cbo: {} };
let geo: any = null;
let comps: string[] = [];
let parametros: Record<string, number> = { base_minima_taxa_mapa: 30 };
let base: Estado;
let estado: Estado;
let validos = new Set<string>();
const mapas: (MapaCoropletico | null)[] = [null, null];
let versao = 0;
const tabelas: Record<string, { arquivo: string; cab: string[]; linhas: (string | number | null)[][] }> = {};
let ordemMun: { col: number; desc: boolean } = { col: 4, desc: true };

// ------------------------------------------------------------------ utilidades
const nomeEscopo = (e: string) => (e === 'pi' ? 'Piauí' : e.startsWith('td-') ? `Território ${terrNomes.get(e.slice(3)) ?? e.slice(3)}` : nomeMun.get(e) ?? e);
const nomeSecao = (s: string) => (codigos.secoes[s] ? `${s} — ${codigos.secoes[s]}` : `Seção ${s}`);
const nomeDivisao = (d: string) => (codigos.divisoes[d] ? `${d} — ${codigos.divisoes[d]}` : `Divisão ${d}`);
const nomeCbo = (c: string) => codigos.cbo[c] || 'descrição não disponível';
const rotTema = (t: string) => (t ? `Seção ${t}${codigos.secoes[t] ? ` (${codigos.secoes[t]})` : ''}` : 'todas as atividades');
const indice = (c: string) => comps.indexOf(c);

/** Índices de competência cobertos pela janela; null se o histórico não basta. */
function janelaIdx(ci: number, jan: 'mes' | '12m'): number[] | null {
  if (ci < 0) return null;
  if (jan === 'mes') return [ci];
  if (ci < 11) return null;
  return Array.from({ length: 12 }, (_, k) => ci - 11 + k);
}

/** Soma linhas de detalhe por chave, restritas à janela e ao tema. */
function somar(det: Detalhe | null, idx: number[] | null, tema: string, secaoCol: 1 | 2, chave: (r: Detalhe['rows'][number]) => string) {
  const out = new Map<string, [number, number]>();
  if (!det || !idx) return out;
  const s = new Set(idx);
  for (const r of det.rows) {
    if (!s.has(r[0])) continue;
    if (tema && r[secaoCol] !== tema) continue;
    const k = chave(r);
    const v = out.get(k) ?? [0, 0];
    v[0] += r[3]; v[1] += r[4];
    out.set(k, v);
  }
  return out;
}

function serieMensal(det: Detalhe | null, tema: string) {
  const adm = new Array(comps.length).fill(0);
  const desl = new Array(comps.length).fill(0);
  if (det) for (const r of det.rows) {
    if (tema && r[1] !== tema) continue;
    adm[r[0]] += r[3]; desl[r[0]] += r[4];
  }
  return { adm, desl, saldo: adm.map((a, i) => a - desl[i]) };
}

const totalJanela = (s: { adm: number[]; desl: number[] }, idx: number[] | null) =>
  idx ? idx.reduce((acc, i) => [acc[0] + s.adm[i], acc[1] + s.desl[i]], [0, 0]) : null;

function anunciar(msg: string) { $('anuncio').textContent = msg; }

// ------------------------------------------------------------------ início
async function iniciar() {
  const [muns, s, cods, g, terr, man] = await Promise.all([
    carregar<Municipio[]>('ref/municipios.json'),
    raiz.dataset.disponivel === '1' ? carregar<SerieEstado>('caged/serie-estado.json') : Promise.resolve(null),
    raiz.dataset.disponivel === '1' ? carregar<Codigos>('ref/codigos.json') : Promise.resolve(null),
    raiz.dataset.geo === '1' ? carregar('geo/municipios-pi.geojson') : Promise.resolve(null),
    carregar<{ territorios: { id: string; nome: string }[] }>('ref/territorios.json'), carregar<any>('meta/manifest.json'),
  ]);
  municipios = muns ?? [];
  municipios.forEach((m) => nomeMun.set(m.c7, m.nome));
  terrNomes = new Map((terr?.territorios ?? []).map((t) => [t.id, t.nome]));
  serie = raiz.dataset.disponivel === '1' ? s : null;
  if (cods) codigos = cods;
  geo = g;
  if (man?.parametros) parametros = man.parametros;
  comps = serie?.comps ?? [];
  validos = new Set([...municipios.map((m) => m.c7), ...[...terrNomes.keys()].map((t) => `td-${t}`)]);
  base = padrao(comps.at(-1) ?? '');
  estado = lerUrl(base, comps, validos);
  preencherControles();
  ligarEventos();
  if (geo) {
    mapas[0] = new MapaCoropletico($('mapa-1'), geo, selecionarMunicipio);
  } else {
    $('mapa-1').innerHTML = '<p class="nota" style="padding:1rem">Malha municipal do IBGE indisponível nesta versão. Consulte a tabela dos municípios.</p>';
    $('f-mapas-duplos').setAttribute('disabled', '');
  }
  await render();
}

function preencherControles() {
  const sel = $<HTMLSelectElement>('f-periodo');
  sel.innerHTML = comps.length ? [...comps].reverse().map((c) => `<option value="${c}">${rotuloComp(c)}</option>`).join('') : '<option>indisponível</option>';
  sel.disabled = !comps.length;
  $('lista-municipios').innerHTML = municipios.map((m) => `<option value="${esc(m.nome)}"></option>`).join('');
  const tema = $<HTMLSelectElement>('f-tema');
  tema.innerHTML = '<option value="">Todas as atividades</option>' +
    Object.keys(codigos.secoes).sort().map((s) => `<option value="${s}">${esc(nomeSecao(s))}</option>`).join('');
  $('f-td').innerHTML = [...terrNomes].map(([id, n]) => `<option value="td-${id}">${esc(n)}</option>`).join('');
}

function sincronizarControles() {
  $<HTMLSelectElement>('f-periodo').value = estado.p;
  document.querySelectorAll<HTMLButtonElement>('[data-janela]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.janela === estado.jan)));
  const abr = estado.esc === 'pi' ? 'pi' : estado.esc.startsWith('td-') ? 'td' : 'm';
  $<HTMLSelectElement>('f-abrangencia').value = abr;
  $('campo-td').hidden = abr !== 'td';
  if (abr === 'td') $<HTMLSelectElement>('f-td').value = estado.esc;
  $<HTMLInputElement>('f-municipio').value = abr === 'm' ? nomeMun.get(estado.esc) ?? '' : '';
  $<HTMLSelectElement>('f-tema').value = estado.tema;
  $<HTMLSelectElement>('f-indicador').value = estado.ind;
  $<HTMLInputElement>('f-mapas-duplos').checked = estado.duplo;
  const aba = estado.aba;
  $('aba-mov').setAttribute('aria-selected', String(aba === 'movimentacao'));
  $('aba-ocup').setAttribute('aria-selected', String(aba === 'ocupacoes'));
  $('aba-mov').tabIndex = aba === 'movimentacao' ? 0 : -1;
  $('aba-ocup').tabIndex = aba === 'ocupacoes' ? 0 : -1;
  $('painel-mov').hidden = aba !== 'movimentacao';
  $('painel-ocup').hidden = aba !== 'ocupacoes';
  // Na aba de ocupações, período, janela e indicador do mapa não se aplicam.
  ['f-periodo', 'f-indicador'].forEach((id) => { $(id).closest<HTMLElement>('.campo')!.hidden = aba === 'ocupacoes'; });
  document.querySelector<HTMLElement>('[data-janela]')!.closest<HTMLElement>('.campo')!.hidden = aba === 'ocupacoes';
  document.querySelectorAll<HTMLAnchorElement>('[data-nav]').forEach((a) => {
    const id = a.dataset.nav;
    if (id === 'painel' || id === 'ocupacoes') a.setAttribute('aria-current', (id === 'ocupacoes') === (aba === 'ocupacoes') ? 'page' : 'false');
  });
  const ehMun = /^\d{7}$/.test(estado.esc);
  const btn = $<HTMLButtonElement>('b-comparar');
  btn.disabled = !ehMun || estado.cmp.includes(estado.esc) || estado.cmp.length >= 3;
  btn.textContent = ehMun && estado.cmp.includes(estado.esc) ? 'Já está na comparação' : estado.cmp.length >= 3 ? 'Comparação completa (3)' : 'Adicionar à comparação';
  $<HTMLAnchorElement>('b-ficha').href = `${BASE}ficha/?esc=${estado.esc}&p=${estado.p}&jan=${estado.jan}${estado.tema ? `&tema=${estado.tema}` : ''}`;
  $('filtros-resumo').textContent = `${nomeEscopo(estado.esc)} · ${estado.p ? rotuloComp(estado.p) : ''}`;
  $('chips-comparacao').innerHTML = estado.cmp.length
    ? estado.cmp.map((c, i) => `<li class="chip"><span class="marcador" style="background:${G.COR_COMPARACAO[i]}" aria-hidden="true"></span>${esc(nomeMun.get(c) ?? c)}<button type="button" data-remover="${c}" aria-label="Remover ${esc(nomeMun.get(c) ?? c)} da comparação">×</button></li>`).join('')
    : '<li class="nota">nenhum município selecionado — escolha um município e use “Adicionar à comparação”.</li>';
}

function mudar(parcial: Partial<Estado>) {
  estado = { ...estado, ...parcial };
  void render();
}

function selecionarMunicipio(c7: string) {
  mudar({ esc: c7 });
  anunciar(`${nomeMun.get(c7)} selecionado`);
}

function ligarEventos() {
  $('f-periodo').addEventListener('change', (e) => mudar({ p: (e.target as HTMLSelectElement).value }));
  document.querySelectorAll<HTMLButtonElement>('[data-janela]').forEach((b) => b.addEventListener('click', () => mudar({ jan: b.dataset.janela as 'mes' | '12m' })));
  $('f-abrangencia').addEventListener('change', (e) => {
    const v = (e.target as HTMLSelectElement).value;
    if (v === 'pi') mudar({ esc: 'pi' });
    else if (v === 'td') { $('campo-td').hidden = false; const t = $<HTMLSelectElement>('f-td').value; if (t) mudar({ esc: t }); }
    else $('f-municipio').focus();
  });
  $('f-td').addEventListener('change', (e) => mudar({ esc: (e.target as HTMLSelectElement).value }));
  const busca = $<HTMLInputElement>('f-municipio');
  const aplicarBusca = () => {
    const alvo = normalizar(busca.value);
    if (!alvo) return;
    const m = municipios.find((x) => normalizar(x.nome) === alvo) ?? municipios.filter((x) => normalizar(x.nome).startsWith(alvo)).at(0);
    if (m) { if (m.c7 !== estado.esc) selecionarMunicipio(m.c7); } else anunciar('Município não encontrado');
  };
  busca.addEventListener('change', aplicarBusca);
  busca.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); aplicarBusca(); } });
  $('f-tema').addEventListener('change', (e) => mudar({ tema: (e.target as HTMLSelectElement).value }));
  $('f-indicador').addEventListener('change', (e) => mudar({ ind: (e.target as HTMLSelectElement).value as Indicador }));
  $('f-mapas-duplos').addEventListener('change', (e) => mudar({ duplo: (e.target as HTMLInputElement).checked }));
  $('b-limpar').addEventListener('click', () => { estado = { ...base, cmp: [] }; void render(); anunciar('Filtros limpos'); });
  $('b-link').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(location.href); anunciar('Link copiado'); $('b-link').textContent = 'Link copiado'; }
    catch { anunciar('Copie o endereço da barra do navegador'); }
    setTimeout(() => ($('b-link').textContent = 'Copiar link'), 2000);
  });
  $('b-comparar').addEventListener('click', () => {
    if (/^\d{7}$/.test(estado.esc) && !estado.cmp.includes(estado.esc) && estado.cmp.length < 3) mudar({ cmp: [...estado.cmp, estado.esc] });
  });
  $('chips-comparacao').addEventListener('click', (e) => {
    const c = (e.target as HTMLElement).dataset.remover;
    if (c) mudar({ cmp: estado.cmp.filter((x) => x !== c) });
  });
  $('b-ver-ocup').addEventListener('click', () => { mudar({ aba: 'ocupacoes' }); $('aba-ocup').focus(); });
  const abas = [$('aba-mov'), $('aba-ocup')];
  abas.forEach((a, i) => {
    a.addEventListener('click', () => mudar({ aba: a.dataset.aba as Estado['aba'] }));
    a.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        const outro = abas[(i + 1) % 2];
        outro.focus();
        mudar({ aba: outro.dataset.aba as Estado['aba'] });
      }
    });
  });
  document.querySelectorAll<HTMLButtonElement>('[data-csv]').forEach((b) => b.addEventListener('click', () => {
    const t = tabelas[b.dataset.csv!];
    if (t) baixarCsv(t.arquivo, t.cab, t.linhas); else anunciar('Não há dados para exportar');
  }));
  $('f-filtro-tabela').addEventListener('input', () => filtrarTabelaMun());
  $('t-municipios').addEventListener('click', (e) => {
    const alvo = e.target as HTMLElement;
    const sel = alvo.closest<HTMLElement>('[data-sel]');
    if (sel) selecionarMunicipio(sel.dataset.sel!);
    const ord = alvo.closest<HTMLElement>('[data-ordem]');
    if (ord) {
      const col = Number(ord.dataset.ordem);
      ordemMun = { col, desc: ordemMun.col === col ? !ordemMun.desc : col !== 0 };
      void render();
    }
  });
  const mq = window.matchMedia('(max-width: 860px)');
  const ajustarDetails = () => { ($('filtros-details') as HTMLDetailsElement).open = !mq.matches; };
  mq.addEventListener('change', ajustarDetails);
  ajustarDetails();
}

// ------------------------------------------------------------------ renderização
async function render() {
  const minha = ++versao;
  sincronizarControles();
  escreverUrl(estado, base);
  if (!serie) { await renderIndisponivel(); return; }
  const ci = indice(estado.p);
  const idx = janelaIdx(ci, estado.jan);
  const idxAnt = janelaIdx(ci - 12, estado.jan);
  const [det, detOc] = await Promise.all([
    carregar<Detalhe>(`caged/detalhe/${estado.esc}-setores.json`),
    carregar<Detalhe>(`caged/detalhe/${estado.esc}-ocupacoes.json`),
  ]);
  if (minha !== versao) return;
  $('painel-contexto').textContent = `${nomeEscopo(estado.esc)} · ${rotuloJanela(estado.p, estado.jan)} · ${rotTema(estado.tema)} · movimentações com ajustes`;

  const sm = serieMensal(det, estado.tema);
  renderKpis(sm, idx, idxAnt);
  await renderMapas(ci);
  if (minha !== versao) return;
  renderResumo(det, idx);
  renderGraficos(sm, det, ci, idx, idxAnt);
  renderTabelas(det, detOc, idx, idxAnt);
  await renderComparacao(idx);
  if (estado.aba === 'ocupacoes') await renderOcupacoes();
}

function renderKpis(sm: ReturnType<typeof serieMensal>, idx: number[] | null, idxAnt: number[] | null) {
  const t = totalJanela(sm, idx);
  const ta = totalJanela(sm, idxAnt);
  const per = rotuloJanela(estado.p, estado.jan);
  const perAnt = idxAnt ? rotuloJanela(comps[idxAnt.at(-1)!], estado.jan) : '';
  const item = (rot: string, v: number | null, va: number | null, sinal: boolean) => `
    <div class="kpi"><dt>${rot} <span class="sr-only">— ${esc(per)}</span></dt>
      <dd>${t ? num(v, sinal) : '<span class="estado indisponivel">indisponível</span>'}
        <span class="comparacao">${t && ta ? `ante ${num(va, sinal)} em ${esc(perAnt)}` : t ? 'sem período comparável no histórico publicado' : 'histórico insuficiente para a janela de 12 meses'}</span></dd></div>`;
  $('kpis').innerHTML =
    item('Admissões (movimentações)', t?.[0] ?? null, ta?.[0] ?? null, false) +
    item('Desligamentos (movimentações)', t?.[1] ?? null, ta?.[1] ?? null, false) +
    item('Saldo (admissões − desligamentos)', t ? t[0] - t[1] : null, ta ? ta[0] - ta[1] : null, true);
}

const ROT_IND: Record<Indicador, string> = {
  saldo: 'Saldo (movimentações)', adm: 'Admissões (movimentações)', desl: 'Desligamentos (movimentações)',
  taxa: 'Variação das admissões em 12 meses ante os 12 meses anteriores (%)',
};

function valoresMapa(p: Periodo | null): Map<string, Valor> {
  const out = new Map<string, Valor>();
  const t = estado.tema || '_';
  for (const m of municipios) {
    if (!p) { out.set(m.c7, { v: null, status: 'indisponivel' }); continue; }
    if (estado.ind === 'taxa') {
      if (!p.a12 || !p.p12) { out.set(m.c7, { v: null, status: 'indisponivel' }); continue; }
      const a = p.a12[m.c7]?.[t]?.[0] ?? 0;
      const b = p.p12[m.c7]?.[t]?.[0] ?? 0;
      if (b < (parametros.base_minima_taxa_mapa ?? 30)) out.set(m.c7, { v: null, status: 'suprimido' });
      else { const v = Math.round((a / b - 1) * 1000) / 10; out.set(m.c7, { v, status: v === 0 ? 'zero' : 'ok' }); }
      continue;
    }
    const bloco = estado.jan === 'mes' ? p.m : p.a12;
    if (!bloco) { out.set(m.c7, { v: null, status: 'indisponivel' }); continue; }
    const [a, d] = bloco[m.c7]?.[t] ?? [0, 0];
    const v = estado.ind === 'adm' ? a : estado.ind === 'desl' ? d : a - d;
    out.set(m.c7, { v, status: v === 0 ? 'zero' : 'ok' });
  }
  return out;
}

let duploAnterior = false;
let ultimosValores = new Map<string, Valor>();
let ultimaEscala: Escala | null = null;

async function renderMapas(ci: number) {
  const pAnt = ci - 12 >= 0 ? comps[ci - 12] : deslocar(estado.p, -12);
  const [p1, p2] = await Promise.all([
    carregar<Periodo>(`caged/periodo/${estado.p}.json`),
    estado.duplo && comps.includes(pAnt) ? carregar<Periodo>(`caged/periodo/${pAnt}.json`) : Promise.resolve(null),
  ]);
  const v1 = valoresMapa(p1);
  const v2 = estado.duplo ? valoresMapa(p2) : null;
  const divergente = estado.ind === 'saldo' || estado.ind === 'taxa';
  const escala = construirEscala([...v1.values(), ...(v2 ? v2.values() : [])], divergente, estado.ind === 'taxa');
  ultimosValores = v1; ultimaEscala = escala;
  const fmt = (x: Valor) => (x.status === 'indisponivel' ? 'dado indisponível' : x.status === 'suprimido' ? 'suprimido (base insuficiente)' : estado.ind === 'taxa' ? pct(x.v) : num(x.v, divergente));
  const perTxt = estado.ind === 'taxa' ? `12 meses até ${rotuloComp(estado.p)}` : rotuloJanela(estado.p, estado.jan);
  $('cap-mapa-1').textContent = `${ROT_IND[estado.ind]} · ${perTxt} · ${rotTema(estado.tema)}`;
  const sel = /^\d{7}$/.test(estado.esc) ? estado.esc : null;
  await mapas[0]?.atualizar(v1, escala, fmt, sel, estado.cmp);
  const fig2 = $('fig-mapa-2');
  fig2.hidden = !estado.duplo;
  $('mapas').classList.toggle('duplo', estado.duplo);
  if (estado.duplo && geo) {
    if (!mapas[1]) mapas[1] = new MapaCoropletico($('mapa-2'), geo, selecionarMunicipio);
    const perAnt = estado.ind === 'taxa' ? `12 meses até ${rotuloComp(pAnt)}` : rotuloJanela(pAnt, estado.jan);
    $('cap-mapa-2').textContent = `${ROT_IND[estado.ind]} · ${perAnt}${p2 ? '' : ' (indisponível no histórico publicado)'} · mesma escala`;
    await mapas[1].atualizar(v2!, escala, fmt, sel, estado.cmp);
  }
  if (duploAnterior !== estado.duplo) { mapas.forEach((m) => m?.redimensionar()); duploAnterior = estado.duplo; }
  $('legenda').innerHTML = escala.legenda.map((l) =>
    `<li><span class="amostra${l.padrao === 'hachura' ? ' hachura' : ''}" style="${l.padrao ? '' : `background:${l.cor}`}" aria-hidden="true"></span>${esc(l.rotulo)}</li>`).join('');
}

function renderResumo(det: Detalhe | null, idx: number[] | null) {
  $('resumo-titulo').textContent = nomeEscopo(estado.esc);
  $('resumo-sub').textContent = `${rotuloJanela(estado.p, estado.jan)} · ${rotTema(estado.tema)}`;
  const porChave = somar(det, idx, estado.tema, 1, (r) => (estado.tema ? r[2] : r[1]));
  const lista = [...porChave].map(([k, [a, d]]) => ({ k, s: a - d })).sort((x, y) => Math.abs(y.s) - Math.abs(x.s)).slice(0, 6);
  $('contrib-titulo').textContent = estado.tema ? 'Divisões que mais contribuíram para o saldo' : 'Atividades (seções CNAE) que mais contribuíram para o saldo';
  $('lista-contrib').innerHTML = lista.length
    ? lista.map((x) => `<li><span>${esc(estado.tema ? nomeDivisao(x.k) : nomeSecao(x.k))}</span><span class="${x.s >= 0 ? 'positivo' : 'negativo'}">${num(x.s, true)}</span></li>`).join('')
    : `<li><span>${idx ? 'Nenhuma movimentação no recorte.' : 'Histórico insuficiente para a janela.'}</span><span></span></li>`;
}

function renderGraficos(sm: ReturnType<typeof serieMensal>, det: Detalhe | null, ci: number, idx: number[] | null, idxAnt: number[] | null) {
  const sub = `${nomeEscopo(estado.esc)} · ${rotTema(estado.tema)} · movimentações por mês, com ajustes · ${G.descricaoPeriodo(comps)}`;
  $('g1-sub').textContent = sub;
  $('g2-sub').textContent = sub;
  G.linhas($('g-fluxos'), comps, [{ nome: 'Admissões', dados: sm.adm, cor: G.COR.adm }, { nome: 'Desligamentos', dados: sm.desl, cor: G.COR.desl }], ci, estado.jan);
  G.barrasSaldo($('g-saldo'), comps, sm.saldo, ci, estado.jan);
  const acum = sm.saldo.map((_, i) => (i < 11 ? null : sm.saldo.slice(i - 11, i + 1).reduce((a, b) => a + b, 0)));
  $('g3-sub').textContent = `${nomeEscopo(estado.esc)} · ${rotTema(estado.tema)} · soma móvel de 12 meses do saldo (movimentações). Não é estoque de empregos.`;
  if (comps.length >= 12) G.linhas($('g-acum'), comps, [{ nome: 'Saldo acumulado em 12 meses', dados: acum, cor: G.COR.adm }], ci, estado.jan);
  else G.vazio($('g-acum'), 'Histórico publicado com menos de 12 competências.');

  const chave = (r: Detalhe['rows'][number]) => (estado.tema ? r[2] : r[1]);
  const atual = somar(det, idx, estado.tema, 1, chave);
  const ant = somar(det, idxAnt, estado.tema, 1, chave);
  if (!idx || !idxAnt) {
    $('g4-sub').textContent = '';
    G.vazio($('g-decomp'), 'Comparação indisponível: o histórico publicado não cobre o mesmo período do ano anterior.');
    return;
  }
  const chaves = new Set([...atual.keys(), ...ant.keys()]);
  const itens = [...chaves].map((k) => {
    const [a, d] = atual.get(k) ?? [0, 0];
    const [a0, d0] = ant.get(k) ?? [0, 0];
    return { k, dv: (a - d) - (a0 - d0) };
  }).filter((x) => x.dv !== 0).sort((x, y) => y.dv - x.dv);
  const mostrar = itens.length > 14 ? [...itens.slice(0, 7), ...itens.slice(-7)] : itens;
  $('g4-sub').textContent = `${nomeEscopo(estado.esc)} · variação do saldo (movimentações): ${rotuloJanela(estado.p, estado.jan)} menos ${rotuloJanela(comps[idxAnt.at(-1)!], estado.jan)}${estado.tema ? '' : ' · clique numa barra para filtrar a atividade'}`;
  if (!mostrar.length) { G.vazio($('g-decomp'), 'Sem variação de saldo entre os períodos.'); return; }
  G.barrasH($('g-decomp'), mostrar.map((x) => (estado.tema ? nomeDivisao(x.k) : nomeSecao(x.k))), mostrar.map((x) => x.dv),
    estado.tema ? undefined : (i) => mudar({ tema: mostrar[i].k }));
}

function tabelaHtml(id: string, cab: { t: string; num?: boolean; ordem?: number }[], linhas: string[], legenda: string) {
  $(id).innerHTML = `<caption>${esc(legenda)}</caption><thead><tr>${cab.map((c) =>
    `<th scope="col"${c.num ? ' class="num"' : ''}${c.ordem !== undefined ? ` aria-sort="${ordemMun.col === c.ordem ? (ordemMun.desc ? 'descending' : 'ascending') : 'none'}"` : ''}>${c.ordem !== undefined ? `<button type="button" class="ordenar" data-ordem="${c.ordem}">${esc(c.t)}</button>` : esc(c.t)}</th>`).join('')}</tr></thead><tbody>${linhas.join('') || `<tr><td colspan="${cab.length}">Sem registros no recorte.</td></tr>`}</tbody>`;
}

const clsNum = (v: number) => (v > 0 ? 'num positivo' : v < 0 ? 'num negativo' : 'num');

function renderTabelas(det: Detalhe | null, detOc: Detalhe | null, idx: number[] | null, idxAnt: number[] | null) {
  const per = rotuloJanela(estado.p, estado.jan);
  const perAnt = idxAnt ? rotuloJanela(comps[idxAnt.at(-1)!], estado.jan) : 'período anterior indisponível';
  const meta = [nomeEscopo(estado.esc), estado.esc, per, estado.tema || 'todas'];
  // Divisões
  const div = somar(det, idx, estado.tema, 1, (r) => `${r[1]}|${r[2]}`);
  const divAnt = somar(det, idxAnt, estado.tema, 1, (r) => `${r[1]}|${r[2]}`);
  const lDiv = [...div].map(([k, [a, d]]) => { const [s, dv] = k.split('|'); const [a0, d0] = divAnt.get(k) ?? [0, 0]; return { s, dv, a, d, sal: a - d, ant: idxAnt ? a0 - d0 : null }; })
    .sort((x, y) => y.sal - x.sal);
  tabelaHtml('t-setores', [{ t: 'Divisão CNAE' }, { t: 'Seção' }, { t: 'Admissões', num: true }, { t: 'Desligamentos', num: true }, { t: 'Saldo', num: true }, { t: 'Saldo no ano anterior', num: true }],
    lDiv.map((x) => `<tr><td>${esc(nomeDivisao(x.dv))}</td><td>${x.s}</td><td class="num">${num(x.a)}</td><td class="num">${num(x.d)}</td><td class="${clsNum(x.sal)}">${num(x.sal, true)}</td><td class="num">${x.ant === null ? '—' : num(x.ant, true)}</td></tr>`),
    `Movimentações por divisão CNAE · ${nomeEscopo(estado.esc)} · ${per} · comparação: ${perAnt}`);
  tabelas.setores = { arquivo: `setores_${estado.esc}_${estado.p}_${estado.jan}${estado.tema ? '_' + estado.tema : ''}.csv`,
    cab: ['escopo', 'codigo_escopo', 'periodo', 'tema', 'secao', 'divisao', 'descricao_divisao', 'admissoes', 'desligamentos', 'saldo', 'saldo_periodo_ano_anterior'],
    linhas: lDiv.map((x) => [...meta, x.s, x.dv, codigos.divisoes[x.dv] ?? '', x.a, x.d, x.sal, x.ant]) };
  // Ocupações
  const oc = somar(detOc, idx, estado.tema, 2, (r) => r[1]);
  const ocAnt = somar(detOc, idxAnt, estado.tema, 2, (r) => r[1]);
  const lOc = [...oc].map(([k, [a, d]]) => { const [a0, d0] = ocAnt.get(k) ?? [0, 0]; return { k, a, d, sal: a - d, ant: idxAnt ? a0 - d0 : null }; })
    .sort((x, y) => y.sal - x.sal || y.a - x.a);
  const LIM = 300;
  tabelaHtml('t-ocupacoes', [{ t: 'Ocupação (CBO 2002)' }, { t: 'Admissões', num: true }, { t: 'Desligamentos', num: true }, { t: 'Saldo', num: true }, { t: 'Saldo no ano anterior', num: true }],
    lOc.slice(0, LIM).map((x) => `<tr><td>${x.k} — ${esc(nomeCbo(x.k))}</td><td class="num">${num(x.a)}</td><td class="num">${num(x.d)}</td><td class="${clsNum(x.sal)}">${num(x.sal, true)}</td><td class="num">${x.ant === null ? '—' : num(x.ant, true)}</td></tr>`),
    `Ocupações por saldo · ${nomeEscopo(estado.esc)} · ${per} · ${rotTema(estado.tema)}${lOc.length > LIM ? ` · exibindo ${LIM} de ${lOc.length} (o CSV traz todas)` : ''}`);
  tabelas.ocupacoes = { arquivo: `ocupacoes_${estado.esc}_${estado.p}_${estado.jan}${estado.tema ? '_' + estado.tema : ''}.csv`,
    cab: ['escopo', 'codigo_escopo', 'periodo', 'tema', 'cbo', 'descricao_cbo', 'admissoes', 'desligamentos', 'saldo', 'saldo_periodo_ano_anterior'],
    linhas: lOc.map((x) => [...meta, x.k, codigos.cbo[x.k] ?? '', x.a, x.d, x.sal, x.ant]) };
  renderTabelaMunicipios();
}

let linhasMun: { c7: string; nome: string; a: number | null; d: number | null; s: number | null; ind: Valor }[] = [];

async function renderTabelaMunicipios() {
  const p = await carregar<Periodo>(`caged/periodo/${estado.p}.json`);
  const t = estado.tema || '_';
  const bloco = p ? (estado.jan === 'mes' ? p.m : p.a12) : null;
  linhasMun = municipios.map((m) => {
    const v = bloco ? bloco[m.c7]?.[t] ?? [0, 0] : null;
    return { c7: m.c7, nome: m.nome, a: v ? v[0] : null, d: v ? v[1] : null, s: v ? v[0] - v[1] : null, ind: ultimosValores.get(m.c7) ?? { v: null, status: 'indisponivel' } };
  });
  const chave = (x: typeof linhasMun[number]) => [x.nome, x.c7, x.a, x.d, x.s, x.ind.v][ordemMun.col];
  linhasMun.sort((x, y) => {
    const a = chave(x), b = chave(y);
    if (a === null || a === undefined) return 1;
    if (b === null || b === undefined) return -1;
    const r = typeof a === 'string' ? a.localeCompare(String(b), 'pt-BR') : (a as number) - (b as number);
    return ordemMun.desc ? -r : r;
  });
  const per = rotuloJanela(estado.p, estado.jan);
  const indTxt = (v: Valor) => v.status === 'indisponivel' ? '<span class="estado indisponivel">indisponível</span>' : v.status === 'suprimido' ? '<span class="estado suprimido">suprimido</span>' : estado.ind === 'taxa' ? pct(v.v) : num(v.v, estado.ind === 'saldo');
  const cel = (v: number | null, sinal = false) => (v === null ? '<span class="estado indisponivel">indisponível</span>' : num(v, sinal));
  $('t-mun-titulo').textContent = `Tabela dos municípios (equivalente ao mapa) · ${per}`;
  tabelaHtml('t-municipios', [{ t: 'Município', ordem: 0 }, { t: 'Código IBGE', ordem: 1 }, { t: 'Admissões', num: true, ordem: 2 }, { t: 'Desligamentos', num: true, ordem: 3 }, { t: 'Saldo', num: true, ordem: 4 }, { t: `Indicador do mapa: ${ROT_IND[estado.ind]}`, num: true, ordem: 5 }],
    linhasMun.map((x) => `<tr data-nome="${esc(normalizar(x.nome))}"${x.c7 === estado.esc ? ' class="selecionado"' : ''}><th scope="row"><button type="button" class="ordenar" data-sel="${x.c7}" aria-label="Selecionar ${esc(x.nome)}">${esc(x.nome)}</button></th><td>${x.c7}</td><td class="num">${cel(x.a)}</td><td class="num">${cel(x.d)}</td><td class="${x.s === null ? 'num' : clsNum(x.s)}">${cel(x.s, true)}</td><td class="num">${indTxt(x.ind)}</td></tr>`),
    `Municípios do Piauí · ${per} · ${rotTema(estado.tema)} · movimentações com ajustes. Zero indica ausência de movimentação; “indisponível” indica competência sem dados publicados; “suprimido” indica base insuficiente para a taxa.`);
  filtrarTabelaMun();
  tabelas.municipios = { arquivo: `municipios_${estado.p}_${estado.jan}${estado.tema ? '_' + estado.tema : ''}.csv`,
    cab: ['codigo_ibge', 'municipio', 'periodo', 'janela', 'tema', 'admissoes', 'desligamentos', 'saldo', 'indicador_mapa', 'valor_indicador', 'situacao_indicador'],
    linhas: linhasMun.map((x) => [x.c7, x.nome, estado.p, estado.jan, estado.tema || 'todas', x.a, x.d, x.s, estado.ind, x.ind.v, x.ind.status]) };
}

function filtrarTabelaMun() {
  const f = normalizar($<HTMLInputElement>('f-filtro-tabela').value);
  document.querySelectorAll<HTMLTableRowElement>('#t-municipios tbody tr[data-nome]').forEach((tr) => { tr.hidden = !!f && !tr.dataset.nome!.includes(f); });
}

async function renderComparacao(idx: number[] | null) {
  const bloco = $('bloco-comparacao');
  bloco.hidden = !estado.cmp.length;
  if (!estado.cmp.length) return;
  const dets = await Promise.all(estado.cmp.map((c) => carregar<Detalhe>(`caged/detalhe/${c}-setores.json`)));
  const series = dets.map((d, i) => ({ nome: nomeMun.get(estado.cmp[i]) ?? estado.cmp[i], dados: serieMensal(d, estado.tema).saldo, cor: G.COR_COMPARACAO[i] }));
  $('g5-sub').textContent = `Saldo mensal (movimentações, com ajustes) · ${rotTema(estado.tema)} · ${G.descricaoPeriodo(comps)}`;
  G.linhas($('g-comparacao'), comps, series, indice(estado.p), estado.jan);
  const per = rotuloJanela(estado.p, estado.jan);
  const linhas = dets.map((d, i) => { const t = totalJanela(serieMensal(d, estado.tema), idx); return { n: series[i].nome, t }; });
  $('t-comparacao').innerHTML = `<caption>Comparação · ${esc(per)} · ${esc(rotTema(estado.tema))}</caption><thead><tr><th scope="col">Município</th><th class="num" scope="col">Admissões</th><th class="num" scope="col">Desligamentos</th><th class="num" scope="col">Saldo</th></tr></thead><tbody>${
    linhas.map((l, i) => `<tr><th scope="row"><span class="amostra" style="display:inline-block;width:10px;height:10px;background:${G.COR_COMPARACAO[i]};margin-right:.4rem" aria-hidden="true"></span>${esc(l.n)}</th><td class="num">${l.t ? num(l.t[0]) : '—'}</td><td class="num">${l.t ? num(l.t[1]) : '—'}</td><td class="num">${l.t ? num(l.t[0] - l.t[1], true) : '—'}</td></tr>`).join('')}</tbody>`;
}

async function renderOcupacoes() {
  const exp = await carregar<Expansao>(`ocupacoes/${estado.esc}.json`);
  const aviso = $('ocup-aviso');
  const t = estado.tema || '_';
  if (!exp) {
    aviso.innerHTML = `<p>Não há ocupações com movimentações suficientes para ${esc(nomeEscopo(estado.esc))}.</p>`;
    G.vazio($('g-expansao'), 'Sem dados para o recorte.');
    $('t-expansao').innerHTML = '';
    tabelas.expansao = undefined as any;
    return;
  }
  const lista: ItemExpansao[] = exp.temas[t] ?? [];
  const pa = exp.periodo_atual, pb = exp.periodo_anterior;
  const rotA = `Admissões ${rotuloCurto(pa[0])}–${rotuloCurto(pa[1])}`;
  const rotB = pb ? `Admissões ${rotuloCurto(pb[0])}–${rotuloCurto(pb[1])}` : '';
  aviso.innerHTML = `<p><strong>${esc(nomeEscopo(estado.esc))} · ${esc(rotTema(estado.tema))}.</strong> Calculado para a competência mais recente (${rotuloComp(exp.comp_final)}), independentemente do período selecionado. ` +
    (exp.janela_completa
      ? `Compara as admissões de ${rotuloComp(pa[0])} a ${rotuloComp(pa[1])} com as de ${rotuloComp(pb![0])} a ${rotuloComp(pb![1])}. `
      : `O histórico publicado tem ${exp.janela_meses} competências; são necessárias 24 para comparar dois períodos de 12 meses. A lista mostra o volume de admissões dos últimos 12 meses. `) +
    `Entram no ranking ocupações com pelo menos ${num(exp.minimo_movimentacoes)} movimentações (admissões + desligamentos) em 12 meses. A taxa é suprimida quando as admissões do período anterior somam menos de ${num(exp.base_minima_taxa)}. “Meses com crescimento” conta em quantos dos 12 meses as admissões superaram as do mesmo mês do ano anterior.</p>`;
  const expandindo = exp.janela_completa ? lista.filter((x) => (x.var_abs ?? 0) > 0) : lista;
  const top = expandindo.slice(0, 15);
  $('g6-sub').textContent = `${nomeEscopo(estado.esc)} · ${rotTema(estado.tema)} · admissões (movimentações) em 12 meses${exp.janela_completa ? ', ordenadas pela variação absoluta' : ''}`;
  if (!top.length) G.vazio($('g-expansao'), 'Nenhuma ocupação em expansão atende aos critérios mínimos neste recorte.');
  else if (exp.janela_completa) G.agrupadoH($('g-expansao'), top.map((x) => `${nomeCbo(x.cbo)} (${x.cbo})`), top.map((x) => x.adm12), top.map((x) => x.adm12_ant ?? 0), rotA, rotB);
  else G.barrasH($('g-expansao'), top.map((x) => `${nomeCbo(x.cbo)} (${x.cbo})`), top.map((x) => x.adm12));
  const conc = (x: ItemExpansao) => (x.concentracao ?? []).map(([c, v, p]) => `${nomeMun.get(c) ?? c} (${num(v)}; ${p.toLocaleString('pt-BR')}%)`).join('; ');
  const concHtml = (x: ItemExpansao) => (x.concentracao ?? []).map(([c, v, p]) => `${esc(nomeMun.get(c) ?? c)} <span class="nota">${num(v)} · ${p.toLocaleString('pt-BR')}%</span>`).join('<br>');
  const cab = [{ t: 'Ocupação (CBO 2002)' }, { t: rotA, num: true }, ...(exp.janela_completa ? [{ t: rotB, num: true }, { t: 'Variação absoluta', num: true }, { t: 'Taxa de variação', num: true }] : []),
    { t: 'Meses com crescimento ante o mesmo mês do ano anterior', num: true }, { t: 'Saldo em 12 meses', num: true }, ...(estado.esc === 'pi' || estado.esc.startsWith('td-') ? [{ t: 'Municípios onde as admissões se concentraram' }] : [])];
  tabelaHtml('t-expansao', cab, lista.map((x) => `<tr><td>${x.cbo} — ${esc(nomeCbo(x.cbo))}</td><td class="num">${num(x.adm12)}</td>${exp.janela_completa
    ? `<td class="num">${num(x.adm12_ant)}</td><td class="${clsNum(x.var_abs ?? 0)}">${num(x.var_abs, true)}</td><td class="num">${x.taxa_status === 'suprimido' ? '<span class="estado suprimido">suprimido</span>' : pct(x.taxa)}</td>` : ''}<td class="num">${x.meses_crescimento ?? '—'} de ${x.meses_comparados}</td><td class="${clsNum(x.saldo12)}">${num(x.saldo12, true)}</td>${cab.length > (exp.janela_completa ? 7 : 4) ? `<td class="conc">${concHtml(x)}</td>` : ''}</tr>`),
    `Ocupações com ao menos ${exp.minimo_movimentacoes} movimentações em 12 meses · ${nomeEscopo(estado.esc)} · ${rotTema(estado.tema)} · até ${rotuloComp(exp.comp_final)}`);
  tabelas.expansao = { arquivo: `ocupacoes_expansao_${estado.esc}_${exp.comp_final}${estado.tema ? '_' + estado.tema : ''}.csv`,
    cab: ['escopo', 'codigo_escopo', 'tema', 'competencia_final', 'cbo', 'descricao_cbo', 'admissoes_12m', 'admissoes_12m_anteriores', 'variacao_absoluta', 'taxa_variacao_pct', 'situacao_taxa', 'meses_crescimento', 'meses_comparados', 'saldo_12m', 'concentracao_municipal'],
    linhas: lista.map((x) => [nomeEscopo(estado.esc), estado.esc, estado.tema || 'todas', exp.comp_final, x.cbo, codigos.cbo[x.cbo] ?? '', x.adm12, x.adm12_ant ?? null, x.var_abs ?? null, x.taxa ?? null, x.taxa_status ?? 'janela_incompleta', x.meses_crescimento ?? null, x.meses_comparados, x.saldo12, conc(x)]) };
}

async function renderIndisponivel() {
  $('painel-contexto').textContent = 'Dados do Novo Caged indisponíveis nesta versão';
  $('kpis').innerHTML = ['Admissões', 'Desligamentos', 'Saldo'].map((r) => `<div class="kpi"><dt>${r}</dt><dd><span class="estado indisponivel">indisponível</span></dd></div>`).join('');
  ['g-fluxos', 'g-saldo', 'g-acum', 'g-decomp', 'g-expansao'].forEach((id) => G.vazio($(id), 'Dados indisponíveis: aguardando a primeira coleta do Novo Caged.'));
  ['f-periodo', 'f-tema', 'f-indicador', 'f-mapas-duplos'].forEach((id) => $(id).setAttribute('disabled', ''));
  ultimosValores = new Map(municipios.map((m) => [m.c7, { v: null, status: 'indisponivel' as const }]));
  const escala = construirEscala([], true, false);
  $('cap-mapa-1').textContent = 'Dados do Novo Caged indisponíveis';
  await mapas[0]?.atualizar(ultimosValores, escala, () => 'dado indisponível', /^\d{7}$/.test(estado.esc) ? estado.esc : null, estado.cmp);
  $('legenda').innerHTML = escala.legenda.filter((l) => l.padrao).map((l) => `<li><span class="amostra hachura" aria-hidden="true"></span>${esc(l.rotulo)}</li>`).join('');
  $('resumo-titulo').textContent = nomeEscopo(estado.esc);
  $('lista-contrib').innerHTML = '<li><span>Indisponível.</span><span></span></li>';
  $('ocup-aviso').innerHTML = '<p>Ocupações em expansão indisponíveis: aguardando a primeira coleta do Novo Caged.</p>';
  linhasMun = municipios.map((m) => ({ c7: m.c7, nome: m.nome, a: null, d: null, s: null, ind: { v: null, status: 'indisponivel' } }));
  tabelaHtml('t-municipios', [{ t: 'Município' }, { t: 'Código IBGE' }, { t: 'Situação' }],
    linhasMun.map((x) => `<tr data-nome="${esc(normalizar(x.nome))}"><th scope="row">${esc(x.nome)}</th><td>${x.c7}</td><td><span class="estado indisponivel">indisponível</span></td></tr>`),
    municipios.length ? 'Municípios do Piauí — dados do Novo Caged indisponíveis' : 'Lista de municípios ainda não coletada');
  ['t-setores', 't-ocupacoes'].forEach((id) => ($(id).innerHTML = '<caption>Indisponível</caption>'));
}

void iniciar();
// Exposto apenas para testes automatizados de interface.
(window as any).__painel = { estado: () => estado, escala: () => ultimaEscala, mapa: () => mapas[0]?.mapa };
