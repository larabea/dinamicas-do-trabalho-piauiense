// Exportação CSV (separador ";" e vírgula decimal, compatível com Excel em português).
export function baixarCsv(nome: string, cabecalho: string[], linhas: (string | number | null)[][]): void {
  const fmt = (v: string | number | null) => {
    if (v === null || v === undefined) return '';
    if (typeof v === 'number') return String(v).replace('.', ',');
    const s = String(v);
    return /[;"\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const corpo = [cabecalho, ...linhas].map((l) => l.map(fmt).join(';')).join('\r\n');
  const blob = new Blob(['﻿' + corpo + '\r\n'], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = nome;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}
