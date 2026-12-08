"""Testes de interface (Playwright) no subcaminho do GitHub Pages, com dados sintéticos.

Requer `npm ci` e um Chromium do Playwright (`python -m playwright install chromium`)
ou Chrome indicado em DTP_CHROME.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect, sync_playwright

from conftest import RAIZ, copiar_repo, porta_livre, rodar

BASE = "/dinamicas-do-trabalho-piauiense/"


@pytest.fixture(scope="session")
def navegador():
    with sync_playwright() as p:
        args = ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
        exe = os.environ.get("DTP_CHROME")
        b = p.chromium.launch(executable_path=exe, args=args) if exe else p.chromium.launch(args=args)
        yield b
        b.close()


@pytest.fixture
def pagina(navegador):
    ctx = navegador.new_context(viewport={"width": 1366, "height": 900}, accept_downloads=True)
    pg = ctx.new_page()
    pg.erros = []  # type: ignore[attr-defined]
    pg.on("pageerror", lambda e: pg.erros.append(str(e)))  # type: ignore[attr-defined]
    pg.on("console", lambda m: m.type == "error" and pg.erros.append(m.text))  # type: ignore[attr-defined]
    pg.on("response", lambda r: r.status >= 400 and pg.erros.append(f"{r.status} {r.url}"))  # type: ignore[attr-defined]
    yield pg
    ctx.close()


def abrir(pg: Page, url: str):
    pg.goto(url)
    pg.wait_for_selector("#kpis .kpi", state="attached")
    pg.wait_for_timeout(800)


def test_home_carrega_no_subcaminho(pagina, site_teste):
    abrir(pagina, site_teste)
    expect(pagina.locator("h1")).to_have_text("Dinâmicas do Trabalho Piauiense")
    expect(pagina.locator(".faixa-teste")).to_contain_text("dados sintéticos")
    expect(pagina.locator(".mudou li")).to_have_count(3)
    expect(pagina.locator("#ft-competencia")).to_have_text("dezembro de 2025")
    expect(pagina.locator("#mapa-1 canvas")).to_be_visible()
    legenda = pagina.locator("#legenda").inner_text()
    for t in ("Zero", "Suprimido", "Dado indisponível"):
        assert t in legenda
    expect(pagina.locator("#t-municipios tbody tr")).to_have_count(224)
    assert all(BASE in u for u in pagina.evaluate("[...document.querySelectorAll('link[href],script[src]')].map(e=>e.href||e.src)"))
    assert pagina.erros == []


def test_busca_selecao_url_e_limpar(pagina, site_teste):
    abrir(pagina, site_teste)
    pagina.fill("#f-municipio", "Município Sintético 010")
    pagina.press("#f-municipio", "Enter")
    expect(pagina.locator("#resumo-titulo")).to_have_text("Município Sintético 010")
    assert re.search(r"esc=\d{7}", pagina.url)
    expect(pagina.locator("#t-municipios tr.selecionado")).to_have_count(1)
    # a URL reproduz a mesma análise
    url = pagina.url
    pagina.select_option("#f-tema", "F")
    pagina.wait_for_timeout(500)
    assert "tema=F" in pagina.url
    url2 = pagina.url
    abrir(pagina, url2)
    expect(pagina.locator("#f-tema")).to_have_value("F")
    expect(pagina.locator("#resumo-titulo")).to_have_text("Município Sintético 010")
    pagina.click("#b-limpar")
    pagina.wait_for_timeout(500)
    expect(pagina.locator("#resumo-titulo")).to_have_text("Piauí")
    assert "esc=" not in pagina.url and "tema=" not in pagina.url
    assert url != url2 and pagina.erros == []


def test_clique_no_mapa(pagina, site_teste):
    abrir(pagina, site_teste)
    pagina.locator("#mapa-1").scroll_into_view_if_needed()
    pagina.wait_for_timeout(300)
    caixa = pagina.locator("#mapa-1").bounding_box()
    # procura um ponto do canvas que contenha um polígono municipal
    ponto = pagina.evaluate("""() => { const m = __painel.mapa(); const c = m.getCanvas().getBoundingClientRect();
        for (let y = 0.3; y < 0.8; y += 0.05) for (let x = 0.3; x < 0.8; x += 0.05) {
          const p = [c.width * x, c.height * y];
          if (m.queryRenderedFeatures(p, { layers: ['preench'] }).length) return p; } return null; }""")
    assert ponto, "nenhum polígono renderizado"
    pagina.mouse.click(caixa["x"] + ponto[0], caixa["y"] + ponto[1])
    pagina.wait_for_timeout(700)
    assert re.search(r"esc=\d{7}", pagina.url), "clique no mapa deveria selecionar um município"
    assert pagina.locator("#resumo-titulo").inner_text() != "Piauí"


def test_comparacao_ate_tres(pagina, site_teste):
    abrir(pagina, site_teste)
    for n in ("001", "002", "003"):
        pagina.fill("#f-municipio", f"Município Sintético {n}")
        pagina.press("#f-municipio", "Enter")
        pagina.wait_for_timeout(300)
        pagina.click("#b-comparar")
        pagina.wait_for_timeout(300)
    expect(pagina.locator("#chips-comparacao .chip")).to_have_count(3)
    pagina.fill("#f-municipio", "Município Sintético 004")
    pagina.press("#f-municipio", "Enter")
    pagina.wait_for_timeout(300)
    expect(pagina.locator("#b-comparar")).to_be_disabled()
    expect(pagina.locator("#bloco-comparacao")).to_be_visible()
    expect(pagina.locator("#t-comparacao tbody tr")).to_have_count(3)
    pagina.locator("#chips-comparacao button").first.click()
    expect(pagina.locator("#chips-comparacao .chip")).to_have_count(2)


def test_estados_sem_dado_e_mapas_lado_a_lado(pagina, site_teste):
    abrir(pagina, site_teste + "?p=202405&ind=taxa")
    texto = pagina.locator("#t-municipios").inner_text()
    assert "indisponível" in texto  # sem 24 meses de histórico para a taxa em 2024
    abrir(pagina, site_teste + "?p=202412&ind=taxa")
    assert "suprimido" in pagina.locator("#t-municipios").inner_text()
    abrir(pagina, site_teste + "?ind=saldo&duplo=1")
    expect(pagina.locator("#fig-mapa-2")).to_be_visible()
    expect(pagina.locator("#cap-mapa-2")).to_contain_text("mesma escala")
    abrir(pagina, site_teste + "?jan=12m&p=202403")
    expect(pagina.locator("#kpis")).to_contain_text("indisponível")
    # município sem movimentações aparece como zero, não como indisponível
    abrir(pagina, site_teste)
    linha = pagina.locator("#t-municipios tbody tr", has_text="Município Sintético 008")
    expect(linha.locator("td").nth(1)).to_have_text("0")


def test_csv_do_recorte(pagina, site_teste, tmp_path):
    abrir(pagina, site_teste + "?tema=G")
    with pagina.expect_download() as d:
        pagina.click("[data-csv='municipios']")
    p = tmp_path / "m.csv"
    d.value.save_as(p)
    linhas = p.read_text(encoding="utf-8-sig").strip().splitlines()
    assert linhas[0].startswith("codigo_ibge;municipio;periodo")
    assert len(linhas) == 225 and ";G;" in linhas[1]
    with pagina.expect_download() as d2:
        pagina.click("[data-csv='ocupacoes']")
    assert d2.value.suggested_filename.startswith("ocupacoes_pi_202512")


def test_ocupacoes_em_expansao(pagina, site_teste, tmp_path):
    abrir(pagina, site_teste + "?aba=ocupacoes")
    expect(pagina.locator("#painel-ocup")).to_be_visible()
    expect(pagina.locator("#ocup-aviso")).to_contain_text("movimentações")
    assert pagina.locator("#t-expansao tbody tr").count() > 3
    expect(pagina.locator("#t-expansao thead")).to_contain_text("Meses com crescimento")
    expect(pagina.locator("#t-expansao thead")).to_contain_text("concentraram")
    with pagina.expect_download() as d:
        pagina.click("[data-csv='expansao']")
    assert d.value.suggested_filename.startswith("ocupacoes_expansao_pi_")


def test_demonstracao_principal(pagina, site_teste):
    """Território → atividade que mais explica → ocupações em expansão → ficha."""
    abrir(pagina, site_teste)
    pagina.fill("#f-municipio", "Município Sintético 001")
    pagina.press("#f-municipio", "Enter")
    pagina.wait_for_timeout(500)
    primeira = pagina.locator("#lista-contrib li").first.inner_text()
    assert "—" in primeira
    pagina.click("#b-ver-ocup")
    expect(pagina.locator("#painel-ocup")).to_be_visible()
    href = pagina.locator("#b-ficha").get_attribute("href")
    assert href and href.startswith(BASE + "ficha/?esc=")
    pagina.goto(site_teste.rsplit(BASE, 1)[0] + href)
    pagina.wait_for_selector("#ficha-corpo section")
    expect(pagina.locator("#ficha-titulo")).to_contain_text("Município Sintético 001")
    expect(pagina.locator("#ficha-corpo")).to_contain_text("Atividade que mais explica a mudança recente")
    expect(pagina.locator("#ficha-corpo")).to_contain_text("Ocupações em expansão")
    expect(pagina.locator("#imprimir")).to_have_text("Imprimir / salvar em PDF")
    assert pagina.locator("nav").count() == 0
    pagina.emulate_media(media="print")
    expect(pagina.locator("#imprimir")).to_be_hidden()
    pdf = pagina.pdf()
    assert len(pdf) > 10000
    assert pagina.erros == []


def test_teclado_e_acessibilidade(pagina, site_teste):
    abrir(pagina, site_teste)
    pagina.keyboard.press("Tab")
    expect(pagina.locator(".pular")).to_be_focused()
    pagina.focus("#aba-mov")
    pagina.keyboard.press("ArrowRight")
    expect(pagina.locator("#aba-ocup")).to_have_attribute("aria-selected", "true")
    sem_rotulo = pagina.evaluate("""[...document.querySelectorAll('input,select')].filter(e =>
        !(e.labels && e.labels.length) && !e.getAttribute('aria-label') && !e.getAttribute('aria-labelledby')).map(e=>e.id)""")
    assert sem_rotulo == []
    foco = pagina.evaluate("getComputedStyle(document.querySelector('#b-limpar'), ':focus-visible').outlineStyle")
    assert foco is not None


def test_celular(navegador, site_teste):
    ctx = navegador.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    abrir(pg, site_teste)
    assert pg.evaluate("document.querySelector('#filtros-details').open") is False
    pg.click("#filtros-details summary")
    expect(pg.locator("#f-periodo")).to_be_visible()
    assert pg.evaluate("document.documentElement.scrollWidth") <= 392
    ctx.close()


def test_paginas_secundarias(pagina, site_teste):
    for rota, texto in (("metodologia/", "Unidade de medida"), ("dados-e-fontes/", "Fontes oficiais")):
        pagina.goto(site_teste + rota)
        expect(pagina.locator("main")).to_contain_text(texto)
    assert pagina.erros == []


@pytest.fixture(scope="session")
def site_vazio(tmp_path_factory):
    """Site compilado sem nenhuma coleta (estado inicial do repositório)."""
    repo = copiar_repo(tmp_path_factory.mktemp("vazio"))
    shutil.rmtree(repo / "public" / "data", ignore_errors=True)
    shutil.rmtree(repo / "data", ignore_errors=True)
    rodar(repo, "publicar", env=dict(os.environ))
    dist = tmp_path_factory.mktemp("dist_vazio")
    env = dict(os.environ, DTP_PUBLIC_DIR=str(repo / "public"))
    npx = "npx.cmd" if os.name == "nt" else "npx"
    subprocess.run([npx, "astro", "build", "--outDir", str(dist)], cwd=RAIZ, env=env, check=True, capture_output=True)
    porta = porta_livre()
    proc = subprocess.Popen([sys.executable, str(RAIZ / "scripts" / "servir_subcaminho.py"), str(dist), str(porta)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)
    yield f"http://127.0.0.1:{porta}{BASE}"
    proc.terminate()


def test_estado_inicial_indisponivel(navegador, site_vazio):
    ctx = navegador.new_context()
    pg = ctx.new_page()
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and erros.append(m.text))
    pg.goto(site_vazio)
    pg.wait_for_selector("#kpis .kpi")
    expect(pg.locator(".aviso.indisponivel").first).to_contain_text("indisponíveis")
    expect(pg.locator("#kpis")).to_contain_text("indisponível")
    expect(pg.locator("#ajuda-td")).to_contain_text("Territórios de Desenvolvimento desabilitados")
    expect(pg.locator("#f-abrangencia option[value='td']")).to_be_disabled()
    pg.goto(site_vazio + "ficha/")
    expect(pg.locator("#ficha-corpo")).to_contain_text("indisponíveis")
    assert erros == []
    ctx.close()
