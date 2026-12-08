// Formatação em português do Brasil.
export const MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
export const MESES_CURTOS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];

export function rotuloComp(c?: string | null): string {
  if (!c || c.length !== 6) return '—';
  return `${MESES[Number(c.slice(4)) - 1]} de ${c.slice(0, 4)}`;
}
export function rotuloCurto(c: string): string {
  return `${MESES_CURTOS[Number(c.slice(4)) - 1]}/${c.slice(2, 4)}`;
}
export function deslocar(c: string, meses: number): string {
  const total = Number(c.slice(0, 4)) * 12 + Number(c.slice(4)) - 1 + meses;
  return `${Math.floor(total / 12)}${String((total % 12) + 1).padStart(2, '0')}`;
}
export function rotuloJanela(c: string, janela: 'mes' | '12m'): string {
  return janela === 'mes' ? rotuloComp(c) : `12 meses até ${rotuloComp(c)} (${rotuloCurto(deslocar(c, -11))}–${rotuloCurto(c)})`;
}
export function num(v: number | null | undefined, sinal = false): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  const s = Math.abs(v).toLocaleString('pt-BR');
  if (v < 0) return `−${s}`;
  return sinal && v > 0 ? `+${s}` : s;
}
export function pct(v: number | null | undefined, sinal = true): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  const s = Math.abs(v).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return `${v < 0 ? '−' : sinal && v > 0 ? '+' : ''}${s}%`;
}
export function esc(t: string): string {
  return t.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!);
}
export function normalizar(t: string): string {
  return t.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
}
