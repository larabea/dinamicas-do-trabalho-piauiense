// Leitura em tempo de build dos metadados publicados (sem JavaScript no navegador).
import fs from 'node:fs';
import path from 'node:path';

const PUB = path.resolve(process.env.DTP_PUBLIC_DIR || path.join(process.cwd(), 'public'), 'data');

export function lerJson<T>(rel: string, padrao: T): T {
  try {
    return JSON.parse(fs.readFileSync(path.join(PUB, rel), 'utf-8')) as T;
  } catch {
    return padrao;
  }
}

export interface Manifesto {
  projeto?: string;
  ambiente?: string;
  gerado_em?: string;
  ultima_coleta_bem_sucedida?: string | null;
  modulos?: Record<string, any>;
  validacao?: { resultado: string; verificacoes: { verificacao: string; resultado: string; detalhe: string }[] };
  reconciliacao?: any[];
}

export const manifesto = (): Manifesto => lerJson<Manifesto>('meta/manifest.json', {});

const MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
export function rotuloComp(c?: string | null): string {
  if (!c || c.length !== 6) return '—';
  return `${MESES[Number(c.slice(4)) - 1]} de ${c.slice(0, 4)}`;
}
export function dataHora(iso?: string | null): string {
  if (!iso) return 'ainda não realizada';
  const d = new Date(iso);
  return d.toLocaleString('pt-BR', { timeZone: 'America/Fortaleza', dateStyle: 'long', timeStyle: 'short' }) + ' (horário de Brasília)';
}
export function fmtNum(v: number, sinal = false): string {
  const s = Math.abs(v).toLocaleString('pt-BR');
  if (!sinal) return v < 0 ? `−${s}` : s;
  return v > 0 ? `+${s}` : v < 0 ? `−${s}` : '0';
}
