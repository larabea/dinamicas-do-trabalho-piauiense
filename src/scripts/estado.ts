// Estado do painel, sincronizado com a URL para permitir compartilhar a análise.
export type Janela = 'mes' | '12m';
export type Indicador = 'saldo' | 'adm' | 'desl' | 'taxa';
export type Aba = 'movimentacao' | 'ocupacoes';
export interface Estado {
  p: string; jan: Janela; esc: string; tema: string; ind: Indicador; cmp: string[]; aba: Aba; duplo: boolean;
}

export function padrao(compMaisRecente: string): Estado {
  return { p: compMaisRecente, jan: 'mes', esc: 'pi', tema: '', ind: 'saldo', cmp: [], aba: 'movimentacao', duplo: false };
}

export function lerUrl(base: Estado, comps: string[], validos: Set<string>): Estado {
  const q = new URLSearchParams(location.search);
  const e: Estado = { ...base, cmp: [] };
  const p = q.get('p');
  if (p && comps.includes(p)) e.p = p;
  if (q.get('jan') === '12m') e.jan = '12m';
  const esc = q.get('esc');
  if (esc && (esc === 'pi' || validos.has(esc))) e.esc = esc;
  const tema = q.get('tema');
  if (tema && /^[A-U]$/.test(tema)) e.tema = tema;
  const ind = q.get('ind');
  if (ind && ['saldo', 'adm', 'desl', 'taxa'].includes(ind)) e.ind = ind as Indicador;
  e.cmp = (q.get('cmp') || '').split(',').filter((c) => validos.has(c) && /^\d{7}$/.test(c)).slice(0, 3);
  if (q.get('aba') === 'ocupacoes') e.aba = 'ocupacoes';
  e.duplo = q.get('duplo') === '1';
  return e;
}

export function escreverUrl(e: Estado, base: Estado): void {
  const q = new URLSearchParams();
  if (e.p) q.set('p', e.p);
  if (e.jan !== 'mes') q.set('jan', e.jan);
  if (e.esc !== 'pi') q.set('esc', e.esc);
  if (e.tema) q.set('tema', e.tema);
  if (e.ind !== 'saldo') q.set('ind', e.ind);
  if (e.cmp.length) q.set('cmp', e.cmp.join(','));
  if (e.aba !== 'movimentacao') q.set('aba', e.aba);
  if (e.duplo) q.set('duplo', '1');
  const s = q.toString();
  history.replaceState(null, '', location.pathname + (s ? `?${s}` : ''));
}
