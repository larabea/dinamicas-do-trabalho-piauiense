// Mapa coroplético com MapLibre GL JS desenhado apenas a partir dos polígonos
// locais do IBGE (sem provedor de mapas, sem token).
import * as maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
// O worker é empacotado pelo Vite como arquivo próprio (caminho relativo ao `base`).
import urlWorker from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';

maplibregl.setWorkerUrl(urlWorker);
import { esc, num, pct } from './formatos';

export type Status = 'ok' | 'zero' | 'indisponivel' | 'suprimido';
export interface Valor { v: number | null; status: Status }

export const COR_ZERO = '#e6e3dc';
export const COR_SUPRIMIDO = '#8c9196';
export const SEQ = ['#d4e4f3', '#a3c4e5', '#6c9fd1', '#3a76b3', '#1b4f86'];
export const DIV_NEG = ['#f1cbb8', '#de8d66', '#b4532d'];
export const DIV_POS = ['#bed6ee', '#6c9fd1', '#1f5c9b'];

export interface Escala {
  tipo: 'seq' | 'div';
  quebras: number[];
  cores: string[];
  cor: (x: Valor) => string;
  legenda: { cor: string; rotulo: string; padrao?: 'hachura' }[];
}

function quantis(vs: number[], qs: number[]): number[] {
  const s = [...vs].sort((a, b) => a - b);
  if (!s.length) return [];
  return qs.map((q) => s[Math.min(s.length - 1, Math.floor(q * (s.length - 1)))]);
}
const arred = (v: number, percentual: boolean) => (percentual ? Math.round(v * 10) / 10 : Math.round(v));

export function construirEscala(valores: Valor[], divergente: boolean, percentual: boolean): Escala {
  const f = (v: number) => (percentual ? pct(v) : num(v, divergente));
  const nums = valores.filter((x) => x.status === 'ok' && x.v !== null && x.v !== 0).map((x) => x.v as number);
  const especiais = [
    { cor: COR_ZERO, rotulo: 'Zero' },
    { cor: COR_SUPRIMIDO, rotulo: 'Suprimido (base insuficiente)' },
    { cor: '#ffffff', rotulo: 'Dado indisponível', padrao: 'hachura' as const },
  ];
  if (!divergente) {
    let q = Array.from(new Set(quantis(nums.filter((v) => v > 0), [0.2, 0.4, 0.6, 0.8]).map((v) => arred(v, percentual))));
    q = q.filter((v) => v > 0);
    const cores = SEQ.slice(SEQ.length - (q.length + 1));
    const classe = (v: number) => { let i = 0; while (i < q.length && v > q[i]) i++; return i; };
    const legenda = cores.map((c, i) => ({
      cor: c,
      rotulo: q.length === 0 ? `> 0` : i === q.length ? `> ${f(q[i - 1])}` : (() => { const lo = i === 0 ? (percentual ? 0.1 : 1) : arred(q[i - 1] + (percentual ? 0.1 : 1), percentual); return lo >= q[i] ? f(q[i]) : `${f(lo)} a ${f(q[i])}`; })(),
    }));
    return {
      tipo: 'seq', quebras: q, cores,
      cor: (x) => (x.status === 'indisponivel' ? '#ffffff' : x.status === 'suprimido' ? COR_SUPRIMIDO : !x.v ? COR_ZERO : cores[classe(x.v)]),
      legenda: [...legenda, ...especiais],
    };
  }
  const abs = nums.map((v) => Math.abs(v));
  let q = Array.from(new Set(quantis(abs, [0.5, 0.85]).map((v) => arred(v, percentual)))).filter((v) => v > 0);
  if (!q.length && abs.length) q = [arred(Math.max(...abs), percentual)];
  const n = q.length + 1;
  // Classe 0 = valores absolutos menores (cor mais clara); classe n-1 = maiores (mais escura).
  const neg = DIV_NEG.slice(DIV_NEG.length - n);
  const pos = DIV_POS.slice(DIV_POS.length - n);
  const passo = percentual ? 0.1 : 1;
  const classe = (a: number) => { let i = 0; while (i < q.length && a > q[i]) i++; return i; };
  const faixa = (i: number, s: 1 | -1) => {
    if (i === q.length) return s > 0 ? `> ${f(q[i - 1] ?? 0)}` : `< ${f(-(q[i - 1] ?? 0))}`;
    const lo = i === 0 ? passo : arred(q[i - 1] + passo, percentual);
    const hi = q[i];
    if (lo >= hi) return f(s * hi);
    return s > 0 ? `${f(lo)} a ${f(hi)}` : `${f(-hi)} a ${f(-lo)}`;
  };
  const legenda = [
    ...Array.from({ length: n }, (_, k) => n - 1 - k).map((i) => ({ cor: neg[i], rotulo: faixa(i, -1) })),
    ...pos.map((c, i) => ({ cor: c, rotulo: faixa(i, 1) })),
  ];
  return {
    tipo: 'div', quebras: q, cores: [...neg, ...pos],
    cor: (x) => {
      if (x.status === 'indisponivel') return '#ffffff';
      if (x.status === 'suprimido') return COR_SUPRIMIDO;
      if (!x.v) return COR_ZERO;
      const i = classe(Math.abs(x.v));
      return x.v > 0 ? pos[i] : neg[i];
    },
    legenda: [...legenda, ...especiais],
  };
}

function hachura(): ImageData {
  const t = 8;
  const c = document.createElement('canvas');
  c.width = c.height = t;
  const g = c.getContext('2d')!;
  g.fillStyle = '#ffffff';
  g.fillRect(0, 0, t, t);
  g.strokeStyle = '#9aa1a7';
  g.lineWidth = 1.2;
  g.beginPath();
  g.moveTo(0, t); g.lineTo(t, 0);
  g.moveTo(-t / 2, t / 2); g.lineTo(t / 2, -t / 2);
  g.moveTo(t / 2, t * 1.5); g.lineTo(t * 1.5, t / 2);
  g.stroke();
  return g.getImageData(0, 0, t, t);
}

export class MapaCoropletico {
  mapa: maplibregl.Map;
  pronto: Promise<void>;
  private geo: any;
  private popup: maplibregl.Popup;
  private rotulos = new Map<string, string>();
  private bbox: [[number, number], [number, number]];

  constructor(el: HTMLElement, geo: any, aoClicar: (c7: string) => void) {
    this.geo = JSON.parse(JSON.stringify(geo));
    const bbox = limites(geo);
    this.bbox = bbox;
    this.mapa = new maplibregl.Map({
      container: el,
      style: { version: 8, sources: {}, layers: [{ id: 'fundo', type: 'background', paint: { 'background-color': '#fbfbfb' } }] },
      bounds: bbox, fitBoundsOptions: { padding: 16 },
      attributionControl: false, dragRotate: false, pitchWithRotate: false, touchPitch: false,
      cooperativeGestures: false,
    });
    this.mapa.touchZoomRotate.disableRotation();
    this.mapa.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    this.mapa.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: 'Malha municipal: IBGE' }));
    this.popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 8 });
    this.pronto = new Promise((ok) => {
      this.mapa.on('load', () => {
        this.mapa.addImage('hachura', hachura(), { pixelRatio: 1 });
        this.mapa.addSource('mun', { type: 'geojson', data: this.geo, promoteId: 'c7' });
        this.mapa.addLayer({ id: 'preench', type: 'fill', source: 'mun', paint: { 'fill-color': ['coalesce', ['get', 'cor'], '#ffffff'], 'fill-opacity': 1 } });
        this.mapa.addLayer({ id: 'indisp', type: 'fill', source: 'mun', filter: ['==', ['get', 'estado'], 'indisponivel'], paint: { 'fill-pattern': 'hachura' } });
        this.mapa.addLayer({ id: 'contorno', type: 'line', source: 'mun', paint: { 'line-color': '#ffffff', 'line-width': 0.6 } });
        this.mapa.addLayer({ id: 'hover', type: 'line', source: 'mun', paint: { 'line-color': '#23272b', 'line-width': ['case', ['boolean', ['feature-state', 'hover'], false], 1.5, 0] } });
        this.mapa.addLayer({ id: 'comparados', type: 'line', source: 'mun', filter: ['in', ['get', 'c7'], ['literal', []]], paint: { 'line-color': '#23272b', 'line-width': 1.5, 'line-dasharray': [2, 1] } });
        this.mapa.addLayer({ id: 'selecionado', type: 'line', source: 'mun', filter: ['==', ['get', 'c7'], ''], paint: { 'line-color': '#0f4c5c', 'line-width': 3 } });
        let hoverId: string | null = null;
        this.mapa.on('mousemove', 'preench', (ev) => {
          const f = ev.features?.[0];
          if (!f) return;
          const id = String(f.properties!.c7);
          if (hoverId && hoverId !== id) this.mapa.setFeatureState({ source: 'mun', id: hoverId }, { hover: false });
          hoverId = id;
          this.mapa.setFeatureState({ source: 'mun', id }, { hover: true });
          this.mapa.getCanvas().style.cursor = 'pointer';
          this.popup.setLngLat(ev.lngLat).setHTML(`<strong>${esc(String(f.properties!.nome))}</strong><br>${esc(this.rotulos.get(id) || '')}`).addTo(this.mapa);
        });
        this.mapa.on('mouseleave', 'preench', () => {
          if (hoverId) this.mapa.setFeatureState({ source: 'mun', id: hoverId }, { hover: false });
          hoverId = null;
          this.mapa.getCanvas().style.cursor = '';
          this.popup.remove();
        });
        this.mapa.on('click', 'preench', (ev) => {
          const f = ev.features?.[0];
          if (f) aoClicar(String(f.properties!.c7));
        });
        ok();
      });
    });
  }

  async atualizar(valores: Map<string, Valor>, escala: Escala, rotulo: (v: Valor) => string, selecionado: string | null, comparados: string[]) {
    await this.pronto;
    for (const f of this.geo.features) {
      const c7 = f.properties.c7;
      const v = valores.get(c7) ?? { v: null, status: 'indisponivel' as Status };
      f.properties.cor = escala.cor(v);
      f.properties.estado = v.status;
      this.rotulos.set(c7, rotulo(v));
    }
    (this.mapa.getSource('mun') as maplibregl.GeoJSONSource).setData(this.geo);
    this.mapa.setFilter('selecionado', ['==', ['get', 'c7'], selecionado || '']);
    this.mapa.setFilter('comparados', ['in', ['get', 'c7'], ['literal', comparados]]);
  }

  redimensionar() {
    this.mapa.resize();
    this.mapa.fitBounds(this.bbox, { padding: 16, animate: false });
  }
}

function limites(geo: any): [[number, number], [number, number]] {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  const visitar = (c: any) => {
    if (typeof c[0] === 'number') {
      x0 = Math.min(x0, c[0]); x1 = Math.max(x1, c[0]); y0 = Math.min(y0, c[1]); y1 = Math.max(y1, c[1]);
    } else c.forEach(visitar);
  };
  geo.features.forEach((f: any) => visitar(f.geometry.coordinates));
  return [[x0, y0], [x1, y1]];
}
