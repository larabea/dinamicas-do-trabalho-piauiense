// Gráficos com Apache ECharts (importação modular).
import * as echarts from 'echarts/core';
import { BarChart, LineChart } from 'echarts/charts';
import { AriaComponent, GridComponent, LegendComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent } from 'echarts/components';
import { CanvasRenderer, SVGRenderer } from 'echarts/renderers';
import { num, pct, rotuloComp, rotuloCurto } from './formatos';

echarts.use([BarChart, LineChart, GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, MarkAreaComponent, AriaComponent, CanvasRenderer, SVGRenderer]);

export const COR = { adm: '#2f6fae', desl: '#b4532d', pos: '#2f6fae', neg: '#b4532d', anterior: '#a9b1b8', texto: '#23272b', texto2: '#565d64', grade: '#e7eaec' };
export const COR_COMPARACAO = ['#257de0', '#f47230', '#00b894'];

const graficos = new Map<HTMLElement, echarts.ECharts>();
let renderizador: 'canvas' | 'svg' = 'canvas';
export function usarSvg() { renderizador = 'svg'; }

function obter(el: HTMLElement): echarts.ECharts {
  let g = graficos.get(el);
  if (!g) {
    g = echarts.init(el, undefined, { renderer: renderizador, locale: 'EN' });
    graficos.set(el, g);
    new ResizeObserver(() => g!.resize()).observe(el);
  }
  return g;
}

const base = () => ({
  animation: false,
  aria: { enabled: true, decal: { show: false } },
  textStyle: { fontFamily: 'Segoe UI, system-ui, Roboto, Arial, sans-serif', color: COR.texto },
  grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
});
const eixoY = (percentual = false) => ({
  type: 'value', axisLabel: { color: COR.texto2, formatter: (v: number) => (percentual ? pct(v, false) : num(v)) },
  splitLine: { lineStyle: { color: COR.grade } }, axisLine: { show: false },
});
const eixoX = (comps: string[]) => ({
  type: 'category', data: comps.map(rotuloCurto), axisTick: { show: false },
  axisLine: { lineStyle: { color: '#b7bec4' } }, axisLabel: { color: COR.texto2, hideOverlap: true },
});
const marcaPeriodo = (comps: string[], ci: number, janela: 'mes' | '12m') =>
  janela === '12m' && ci >= 11
    ? { markArea: { silent: true, itemStyle: { color: 'rgba(15,76,92,0.07)' }, data: [[{ xAxis: rotuloCurto(comps[ci - 11]) }, { xAxis: rotuloCurto(comps[ci]) }]] } }
    : { markLine: { silent: true, symbol: 'none', lineStyle: { color: '#0f4c5c', type: 'dashed' }, label: { show: false }, data: [{ xAxis: rotuloCurto(comps[ci]) }] } };

export function vazio(el: HTMLElement, msg: string) {
  graficos.get(el)?.dispose();
  graficos.delete(el);
  el.innerHTML = `<p class="nota" style="padding:1rem;border:1px dashed #b7bec4;border-radius:4px">${msg}</p>`;
}

function preparar(el: HTMLElement) {
  if (el.firstElementChild?.tagName === 'P') el.innerHTML = '';
}

export function linhas(el: HTMLElement, comps: string[], series: { nome: string; dados: (number | null)[]; cor: string }[], ci: number, janela: 'mes' | '12m') {
  preparar(el);
  obter(el).setOption({
    ...base(),
    legend: { top: 0, left: 0, icon: 'roundRect', itemWidth: 14, itemHeight: 3, textStyle: { color: COR.texto2 } },
    tooltip: { trigger: 'axis', axisPointer: { type: 'line' }, valueFormatter: (v: number) => num(v) },
    xAxis: eixoX(comps), yAxis: eixoY(),
    series: series.map((s, k) => ({
      name: s.nome, type: 'line', data: s.dados, symbol: 'circle', symbolSize: 5, showSymbol: false,
      lineStyle: { width: 2, color: s.cor }, itemStyle: { color: s.cor }, connectNulls: false,
      ...(k === 0 ? marcaPeriodo(comps, ci, janela) : {}),
    })),
  }, true);
}

export function barrasSaldo(el: HTMLElement, comps: string[], dados: (number | null)[], ci: number, janela: 'mes' | '12m', nome = 'Saldo') {
  preparar(el);
  obter(el).setOption({
    ...base(),
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v: number) => num(v, true) },
    xAxis: eixoX(comps), yAxis: eixoY(),
    series: [{
      name: nome, type: 'bar', barMaxWidth: 18,
      data: dados.map((v) => ({ value: v, itemStyle: { color: (v ?? 0) >= 0 ? COR.pos : COR.neg, borderRadius: (v ?? 0) >= 0 ? [3, 3, 0, 0] : [0, 0, 3, 3] } })),
      ...marcaPeriodo(comps, ci, janela),
    }],
  }, true);
}

export function barrasH(el: HTMLElement, categorias: string[], valores: number[], aoClicar?: (i: number) => void) {
  preparar(el);
  const g = obter(el);
  g.setOption({
    ...base(),
    grid: { left: 8, right: 48, top: 8, bottom: 8, containLabel: true },
    tooltip: { trigger: 'item', valueFormatter: (v: number) => num(v, true) },
    xAxis: { ...eixoY(), type: 'value' },
    yAxis: { type: 'category', data: categorias, inverse: true, axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: COR.texto, width: 180, overflow: 'truncate' } },
    series: [{
      name: 'Variação do saldo', type: 'bar', barMaxWidth: 14,
      data: valores.map((v) => ({ value: v, itemStyle: { color: v >= 0 ? COR.pos : COR.neg, borderRadius: v >= 0 ? [0, 3, 3, 0] : [3, 0, 0, 3] } })),
      label: { show: true, position: 'right', color: COR.texto2, formatter: (p: any) => num(p.value, true) },
    }],
  }, true);
  g.off('click');
  if (aoClicar) g.on('click', (p: any) => aoClicar(p.dataIndex));
}

export function agrupadoH(el: HTMLElement, categorias: string[], atual: number[], anterior: number[], rotAtual: string, rotAnterior: string) {
  preparar(el);
  obter(el).setOption({
    ...base(),
    grid: { left: 8, right: 56, top: 32, bottom: 8, containLabel: true },
    legend: { top: 0, left: 0, textStyle: { color: COR.texto2 } },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v: number) => num(v) },
    xAxis: { ...eixoY(), type: 'value' },
    yAxis: { type: 'category', data: categorias, inverse: true, axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: COR.texto, width: 200, overflow: 'truncate' } },
    series: [
      { name: rotAnterior, type: 'bar', data: anterior, barMaxWidth: 10, barGap: '20%', itemStyle: { color: COR.anterior, borderRadius: [0, 3, 3, 0] } },
      { name: rotAtual, type: 'bar', data: atual, barMaxWidth: 10, itemStyle: { color: COR.adm, borderRadius: [0, 3, 3, 0] },
        label: { show: true, position: 'right', color: COR.texto2, formatter: (p: any) => num(p.value) } },
    ],
  }, true);
}

export function descricaoPeriodo(comps: string[]) {
  return comps.length ? `${rotuloComp(comps[0])} a ${rotuloComp(comps[comps.length - 1])}` : '';
}
