// @ts-check
import { defineConfig } from 'astro/config';

// O endereço publicado é https://USUARIO.github.io/REPOSITORIO/.
// No GitHub Actions, SITE_URL e BASE_PATH vêm de actions/configure-pages.
const site = process.env.SITE_URL || 'https://usuario.github.io';
const base = process.env.BASE_PATH || '/dinamicas-do-trabalho-piauiense';

export default defineConfig({
  // DTP_PUBLIC_DIR permite compilar com um conjunto de dados de teste sem tocar em public/.
  publicDir: process.env.DTP_PUBLIC_DIR || './public',
  site,
  base,
  trailingSlash: 'always',
  build: { format: 'directory' },
  output: 'static',
  vite: { build: { chunkSizeWarningLimit: 1500 }, worker: { format: 'es' } },
});
