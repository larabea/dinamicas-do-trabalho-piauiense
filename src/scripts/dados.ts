// Carregamento dos arquivos estáticos agregados (com cache em memória).
export const BASE: string = (document.body.dataset.base || '/').replace(/\/?$/, '/');
const cache = new Map<string, Promise<any>>();

export function url(rel: string): string {
  return `${BASE}data/${rel}`;
}

export function carregar<T = any>(rel: string): Promise<T | null> {
  if (!cache.has(rel)) {
    cache.set(rel, fetch(url(rel), { cache: 'no-cache' })
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null));
  }
  return cache.get(rel)!;
}

export interface Municipio { c7: string; c6: string; nome: string; td: string | null }
export interface SerieEstado {
  comps: string[]; ajustes_declarados_ate: string;
  com_ajustes: { adm: number[]; desl: number[]; saldo: number[] };
  sem_ajustes: { adm: number[]; desl: number[]; saldo: number[] };
  municipio_nao_identificado: number[];
}
export interface Detalhe { comps: string[]; campos: string[]; rows: [number, string, string, number, number][] }
export interface Periodo {
  comp: string;
  m: Record<string, Record<string, [number, number]>>;
  a12: Record<string, Record<string, [number, number]>> | null;
  p12: Record<string, Record<string, [number, number]>> | null;
}
export interface Codigos { secoes: Record<string, string>; divisoes: Record<string, string>; cbo: Record<string, string> }
export interface ItemExpansao {
  cbo: string; adm12: number; desl12: number; saldo12: number; adm12_ant?: number; var_abs?: number;
  taxa?: number | null; taxa_status?: string; meses_crescimento?: number | null; meses_comparados: number;
  concentracao?: [string, number, number][];
}
export interface Expansao {
  comp_final: string; janela_meses: number; janela_completa: boolean;
  periodo_atual: [string, string]; periodo_anterior: [string, string] | null;
  minimo_movimentacoes: number; base_minima_taxa: number; temas: Record<string, ItemExpansao[]>;
}

/** Nome do arquivo de detalhe para um escopo ("pi", código IBGE ou "td-ID"). */
export const arqEscopo = (e: string) => e;
