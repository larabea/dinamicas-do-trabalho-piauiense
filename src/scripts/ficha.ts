// Ficha territorial para impressão: evidências para planejamento de qualificação.
import { carregar, type Codigos, type Detalhe, type Expansao, type Municipio } from './dados';
import { esc, num, pct, rotuloComp, rotuloJanela } from './formatos';
import * as G from './graficos';

G.usarSvg();
const $ = (id: string) => document.getElementById(id)!;
const q = new URLSearchParams(location.search);

async function iniciar() {
  $('imprimir').addEventListener('click', () => window.print());
  const voltar = $('voltar') as HTMLAnchorElement;
  voltar.href = `${voltar.getAttribute('href')}?${q.toString()}`;
  $('ficha-link').textContent = `Recorte: ${location.href}`;
  if ($('ficha').dataset.disponivel !== '1') {
    $('ficha-corpo').innerHTML = '<div class="aviso indisponivel"><p>Dados do Novo Caged indisponíveis nesta versão. A ficha será gerada após a primeira coleta.</p></div>';
    return;
  }
  const [muns, cods, terr] = await Promise.all([
    carregar<Municipio[]>('ref/municipios.json'), carregar<Codigos>('ref/codigos.json'),
    carregar<{ territorios: { id: string; nome: string }[] }>('ref/territorios.json'),
  ]);
  const nomes = new Map((muns ?? []).map((m) => [m.c7, m.nome]));
  const tn = new Map((terr?.territorios ?? []).map((t) => [t.id, t.nome]));
  const codigos = cods ?? { secoes: {}, divisoes: {}, cbo: {} };
  const escopo = /^(pi|\d{7}|td-[\w-]+)$/.test(q.get('esc') ?? '') ? q.get('esc')! : 'pi';
  const nomeEscopo = escopo === 'pi' ? 'Piauí' : escopo.startsWith('td-') ? `Território ${tn.get(escopo.slice(3)) ?? escopo}` : nomes.get(escopo) ?? escopo;
  const tema = /^[A-U]$/.test(q.get('tema') ?? '') ? q.get('tema')! : '';
  const jan = q.get('jan') === '12m' ? '12m' : 'mes';
  const [det, detOc, exp] = await Promise.all([
    carregar<Detalhe>(`caged/detalhe/${escopo}-setores.json`), carregar<Detalhe>(`caged/detalhe/${escopo}-ocupacoes.json`),
    carregar<Expansao>(`ocupacoes/${escopo}.json`),
  ]);
  if (!det) { $('ficha-corpo').innerHTML = '<p>Sem dados para este recorte.</p>'; return; }
  const comps = det.comps;
  const p = comps.includes(q.get('p') ?? '') ? q.get('p')! : comps[comps.length - 1];
  const ci = comps.indexOf(p);
  const janela = (c: number) => (c < 0 ? null : jan === 'mes' ? [c] : c >= 11 ? Array.from({ length: 12 }, (_, k) => c - 11 + k) : null);
  const idx = janela(ci), idxA = janela(ci - 12);
  const nomeSec = (s: string) => `${s} — ${codigos.secoes[s] ?? 'seção'}`;
  const nomeDiv = (d: string) => `${d} — ${codigos.divisoes[d] ?? 'divisão'}`;
  const nomeCbo = (c: string) => `${codigos.cbo[c] || 'ocupação'} (${c})`;
  document.title = `Ficha — ${nomeEscopo} · Dinâmicas do Trabalho Piauiense`;
  $('ficha-titulo').textContent = `Ficha territorial — ${nomeEscopo}`;
  $('ficha-sub').textContent = `Período: ${rotuloJanela(p, jan)} · Tema: ${tema ? nomeSec(tema) : 'todas as atividades'}`;

  const soma = (d: Detalhe | null, ix: number[] | null, secCol: 1 | 2, chave: (r: any) => string) => {
    const o = new Map<string, [number, number]>();
    if (!d || !ix) return o;
    const s = new Set(ix);
    for (const r of d.rows) { if (!s.has(r[0]) || (tema && r[secCol] !== tema)) continue; const k = chave(r); const v = o.get(k) ?? [0, 0]; v[0] += r[3]; v[1] += r[4]; o.set(k, v); }
    return o;
  };
  const tot = (m: Map<string, [number, number]>) => [...m.values()].reduce((a, v) => [a[0] + v[0], a[1] + v[1]], [0, 0]);
  const t = soma(det, idx, 1, () => '_'), ta = soma(det, idxA, 1, () => '_');
  const [a, d] = tot(t), [a0, d0] = tot(ta);
  const perA = idxA ? rotuloJanela(comps[ci - 12], jan) : null;

  // Atividade que mais explica a mudança
  const ch = (r: any) => (tema ? r[2] : r[1]);
  const at = soma(det, idx, 1, ch), an = soma(det, idxA, 1, ch);
  const dif = [...new Set([...at.keys(), ...an.keys()])].map((k) => {
    const [x, y] = at.get(k) ?? [0, 0]; const [x0, y0] = an.get(k) ?? [0, 0];
    return { k, s: x - y, s0: x0 - y0, dv: x - y - (x0 - y0) };
  }).sort((u, v) => Math.abs(v.dv) - Math.abs(u.dv));
  const varTotal = (a - d) - (a0 - d0);
  const lider = dif[0];
  const nomeK = (k: string) => (tema ? nomeDiv(k) : nomeSec(k));
  let evid = '';
  if (idxA && lider) {
    evid = `<p>O saldo variou <strong>${num(varTotal, true)}</strong> movimentações entre ${esc(perA!)} e ${esc(rotuloJanela(p, jan))}. A atividade com maior variação absoluta foi <strong>${esc(nomeK(lider.k))}</strong>: saldo de ${num(lider.s, true)}, ante ${num(lider.s0, true)} (variação de ${num(lider.dv, true)}).</p>`;
  } else evid = '<p>O histórico publicado não cobre o mesmo período do ano anterior; a comparação não é possível.</p>';

  // Ocupações
  const oc = soma(detOc, idx, 2, (r) => r[1]);
  const topOc = [...oc].map(([k, [x, y]]) => ({ k, x, y, s: x - y })).sort((u, v) => v.s - u.s).slice(0, 10);
  const secLider = !tema && lider ? lider.k : tema;
  const listaExp = exp ? (exp.temas[secLider || '_'] ?? []).filter((x) => !exp.janela_completa || (x.var_abs ?? 0) > 0).slice(0, 10) : [];
  const listaExpTodas = exp ? (exp.temas[tema || '_'] ?? []).filter((x) => !exp.janela_completa || (x.var_abs ?? 0) > 0).slice(0, 10) : [];
  const tabExp = (l: typeof listaExp, titulo: string) => l.length ? `
    <table><caption>${esc(titulo)}</caption><thead><tr><th>Ocupação</th><th class="num">Admissões 12 meses</th>${exp!.janela_completa ? '<th class="num">12 meses anteriores</th><th class="num">Variação</th><th class="num">Taxa</th>' : ''}<th class="num">Meses com crescimento</th></tr></thead>
    <tbody>${l.map((x) => `<tr><td>${esc(nomeCbo(x.cbo))}</td><td class="num">${num(x.adm12)}</td>${exp!.janela_completa ? `<td class="num">${num(x.adm12_ant)}</td><td class="num">${num(x.var_abs, true)}</td><td class="num">${x.taxa_status === 'suprimido' ? 'suprimido' : pct(x.taxa)}</td>` : ''}<td class="num">${x.meses_crescimento ?? '—'} de ${x.meses_comparados}</td></tr>`).join('')}</tbody></table>` : `<p class="nota">${esc(titulo)}: nenhuma ocupação atende aos critérios mínimos.</p>`;

  $('ficha-corpo').innerHTML = `
    <section class="secao"><h2>Resumo</h2>
      <table><thead><tr><th>Indicador (movimentações)</th><th class="num">${esc(rotuloJanela(p, jan))}</th><th class="num">${perA ? esc(perA) : 'Ano anterior'}</th></tr></thead><tbody>
        <tr><td>Admissões</td><td class="num">${num(a)}</td><td class="num">${idxA ? num(a0) : '—'}</td></tr>
        <tr><td>Desligamentos</td><td class="num">${num(d)}</td><td class="num">${idxA ? num(d0) : '—'}</td></tr>
        <tr><td>Saldo</td><td class="num">${num(a - d, true)}</td><td class="num">${idxA ? num(a0 - d0, true) : '—'}</td></tr></tbody></table>
    </section>
    <section class="secao"><h2>Saldo mensal</h2><p class="nota">${esc(nomeEscopo)} · ${tema ? esc(nomeSec(tema)) : 'todas as atividades'} · movimentações com ajustes · ${rotuloComp(comps[0])} a ${rotuloComp(comps[comps.length - 1])}</p><div id="ficha-grafico" style="width:100%;height:240px"></div></section>
    <section class="secao"><h2>Atividade que mais explica a mudança recente</h2>${evid}
      ${idxA ? `<table><caption>Variação do saldo por ${tema ? 'divisão' : 'seção'} CNAE</caption><thead><tr><th>Atividade</th><th class="num">Saldo atual</th><th class="num">Saldo ano anterior</th><th class="num">Variação</th></tr></thead><tbody>${dif.slice(0, 10).map((x) => `<tr><td>${esc(nomeK(x.k))}</td><td class="num">${num(x.s, true)}</td><td class="num">${num(x.s0, true)}</td><td class="num">${num(x.dv, true)}</td></tr>`).join('')}</tbody></table>` : ''}
    </section>
    <section class="secao"><h2>Ocupações em expansão</h2>
      <p class="nota">${exp ? `Até ${rotuloComp(exp.comp_final)}. ${exp.janela_completa ? `Admissões de ${rotuloComp(exp.periodo_atual[0])} a ${rotuloComp(exp.periodo_atual[1])} comparadas às de ${rotuloComp(exp.periodo_anterior![0])} a ${rotuloComp(exp.periodo_anterior![1])}.` : `Histórico com ${exp.janela_meses} competências: comparação de 24 meses indisponível.`} Mínimo de ${exp.minimo_movimentacoes} movimentações em 12 meses; taxa suprimida com base inferior a ${exp.base_minima_taxa} admissões.` : 'Indisponível para este recorte.'}</p>
      ${exp && secLider ? tabExp(listaExp, `Na atividade ${nomeSec(secLider)}`) : ''}
      ${exp ? tabExp(listaExpTodas, tema ? `Em ${nomeSec(tema)}` : 'Em todas as atividades') : ''}
    </section>
    <section class="secao"><h2>Ocupações com maior saldo no período</h2>
      <table><thead><tr><th>Ocupação</th><th class="num">Admissões</th><th class="num">Desligamentos</th><th class="num">Saldo</th></tr></thead><tbody>${topOc.map((x) => `<tr><td>${esc(nomeCbo(x.k))}</td><td class="num">${num(x.x)}</td><td class="num">${num(x.y)}</td><td class="num">${num(x.s, true)}</td></tr>`).join('') || '<tr><td colspan="4">Sem movimentações.</td></tr>'}</tbody></table>
    </section>
    <section class="secao"><h2>Limitações</h2><ul class="nota">
      <li>Contagem de movimentações: a mesma pessoa pode aparecer mais de uma vez.</li>
      <li>Competências recentes podem ser revisadas por declarações fora do prazo e exclusões.</li>
      <li>O município é o do estabelecimento empregador. Em recortes pequenos, poucas empresas podem determinar o resultado.</li>
      <li>Aumento de admissões não implica saldo positivo; confira desligamentos e saldo.</li></ul></section>`;
  const serie = comps.map((_, i) => det.rows.filter((r) => r[0] === i && (!tema || r[1] === tema)).reduce((s, r) => s + r[3] - r[4], 0));
  G.barrasSaldo($('ficha-grafico'), comps, serie, ci, jan);
}
void iniciar();
