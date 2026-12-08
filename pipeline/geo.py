"""Municípios e geometria oficiais do IBGE para o Piauí.

Saídas versionadas:
- data/ref/municipios_pi.csv          (codigo_ibge, codigo_6, nome)
- data/ref/conversao_codigos.csv      (fonte, codigo_fonte, codigo_ibge)
- data/geo/municipios_pi.geojson      (geometria simplificada, propriedades c7/nome)
- data/geo/municipios_pi.meta.json    (fonte, período, parâmetros, hash, data de coleta)
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any

from .common import (LOG, RAIZ, Caminhos, FalhaPipeline, agora_iso, baixar_http,
                     escrever_json, ler_json, sha256_arquivo)


def _fonte_local() -> Path | None:
    v = os.environ.get("DTP_IBGE_LOCAL")
    return Path(v) if v else None


def obter_municipios(cfg: dict[str, Any], cam: Caminhos) -> list[dict[str, str]]:
    uf = cfg["projeto"]["uf_codigo"]
    local = _fonte_local()
    destino = cam.cache / "ibge" / f"municipios_{uf}.json"
    if local:
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local / "municipios.json", destino)
        url = f"local:{local / 'municipios.json'}"
    else:
        url = cfg["ibge_localidades"]["url_municipios_uf"].format(uf=uf)
        baixar_http(url, destino, cfg)
    with open(destino, encoding="utf-8") as f:
        brutos = json.load(f)
    municipios = []
    for m in brutos:
        c7 = str(m["id"])
        municipios.append({"codigo_ibge": c7, "codigo_6": c7[:6], "nome": m["nome"]})
    municipios.sort(key=lambda r: r["codigo_ibge"])
    validar_municipios(municipios, cfg)
    escrever_csv(cam.ref / "municipios_pi.csv", ["codigo_ibge", "codigo_6", "nome"], municipios)
    conv = [{"fonte": "novo_caged", "codigo_fonte": m["codigo_6"], "codigo_ibge": m["codigo_ibge"]}
            for m in municipios]
    escrever_csv(cam.ref / "conversao_codigos.csv", ["fonte", "codigo_fonte", "codigo_ibge"], conv)
    escrever_json(cam.ref / "municipios_pi.meta.json", {
        "fonte": "IBGE — API de Localidades v1",
        "url": url,
        "coletado_em": agora_iso(),
        "registros": len(municipios),
        "sha256_bruto": sha256_arquivo(destino),
    }, compacto=False)
    LOG.info("Municípios IBGE: %d registros", len(municipios))
    return municipios


def validar_municipios(municipios: list[dict[str, str]], cfg: dict[str, Any]) -> None:
    uf = str(cfg["projeto"]["uf_codigo"])
    esperados = int(cfg["projeto"]["municipios_esperados"])
    codigos = [m["codigo_ibge"] for m in municipios]
    if len(codigos) != esperados:
        raise FalhaPipeline(f"Esperados {esperados} municípios, recebidos {len(codigos)}")
    if len(set(codigos)) != len(codigos):
        raise FalhaPipeline("Códigos IBGE duplicados na lista de municípios")
    for c in codigos:
        if len(c) != 7 or not c.isdigit() or not c.startswith(uf):
            raise FalhaPipeline(f"Código IBGE inválido: {c}")
    seis = [c[:6] for c in codigos]
    if len(set(seis)) != len(seis):
        raise FalhaPipeline("Conversão 6→7 dígitos ambígua: prefixos de 6 dígitos repetidos")


def obter_malha(cfg: dict[str, Any], cam: Caminhos, municipios: list[dict[str, str]]) -> None:
    mcfg = cfg["ibge_malhas"]
    uf = cfg["projeto"]["uf_codigo"]
    bruto = cam.cache / "ibge" / f"malha_{uf}_{mcfg['periodo']}.geojson"
    local = _fonte_local()
    if local:
        bruto.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local / "malha.geojson", bruto)
        url = f"local:{local / 'malha.geojson'}"
    else:
        # Parâmetros codificados (o "+" de vnd.geo+json precisa virar %2B).
        # Tenta o período configurado e, se a API recusar, os períodos alternativos.
        url = ""
        erros = []
        for periodo in [mcfg["periodo"], *mcfg.get("periodos_alternativos", [])]:
            consulta = urllib.parse.urlencode({"periodo": periodo, "intrarregiao": mcfg["intrarregiao"],
                                               "qualidade": mcfg["qualidade"], "formato": mcfg["formato"]})
            url = f"{mcfg['url_malha_uf'].format(uf=uf)}?{consulta}"
            try:
                baixar_http(url, bruto, cfg)
                mcfg = {**mcfg, "periodo": periodo}
                break
            except FalhaPipeline as exc:
                erros.append(f"{periodo}: {exc}")
                LOG.warning("Malha IBGE indisponível para o período %s", periodo)
        else:
            raise FalhaPipeline("Malha IBGE: " + " | ".join(erros))

    simplificado = cam.cache / "ibge" / "malha_simplificada.geojson"
    mapshaper = RAIZ / "node_modules" / ".bin" / ("mapshaper.cmd" if os.name == "nt" else "mapshaper")
    if not mapshaper.exists():
        raise FalhaPipeline("mapshaper não encontrado: rode `npm ci` antes do pipeline")
    subprocess.run([str(mapshaper), str(bruto), "-simplify", mcfg["simplificacao_percentual"],
                    "keep-shapes", "-o", "format=geojson", "precision=0.00001", str(simplificado)],
                   check=True, capture_output=True)
    with open(simplificado, encoding="utf-8") as f:
        gj = json.load(f)

    nomes = {m["codigo_ibge"]: m["nome"] for m in municipios}
    feats = []
    for ft in gj["features"]:
        props = ft.get("properties") or {}
        c7 = str(props.get("codarea") or props.get("id") or props.get("CD_MUN") or "")
        if c7 not in nomes:
            raise FalhaPipeline(f"Feição com código desconhecido na malha: {c7!r}")
        if not ft.get("geometry"):
            raise FalhaPipeline(f"Geometria vazia para {c7}")
        feats.append({"type": "Feature", "properties": {"c7": c7, "nome": nomes[c7]},
                      "geometry": ft["geometry"]})
    feats.sort(key=lambda f: f["properties"]["c7"])
    faltantes = sorted(set(nomes) - {f["properties"]["c7"] for f in feats})
    if faltantes or len(feats) != len(nomes):
        raise FalhaPipeline(f"Malha incompleta: {len(feats)} feições; faltam {faltantes[:5]}")
    escrever_json(cam.geo / "municipios_pi.geojson", {"type": "FeatureCollection", "features": feats})
    escrever_json(cam.geo / "municipios_pi.meta.json", {
        "fonte": "IBGE — API de Malhas Geográficas v3",
        "url": url,
        "periodo_malha": mcfg["periodo"],
        "qualidade": mcfg["qualidade"],
        "simplificacao": f"mapshaper -simplify {mcfg['simplificacao_percentual']} keep-shapes",
        "coletado_em": agora_iso(),
        "feicoes": len(feats),
        "sha256_bruto": sha256_arquivo(bruto),
        "sha256_publicado": sha256_arquivo(cam.geo / "municipios_pi.geojson"),
    }, compacto=False)
    LOG.info("Malha IBGE: %d feições simplificadas", len(feats))


def carregar_municipios(cam: Caminhos) -> list[dict[str, str]]:
    p = cam.ref / "municipios_pi.csv"
    if not p.exists():
        return []
    with open(p, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def carregar_territorios(cfg: dict[str, Any], municipios: list[dict[str, str]]) -> dict[str, Any]:
    """Carrega e valida a composição dos Territórios de Desenvolvimento.
    Retorna {"habilitado": bool, "justificativa": str, "mapa": {c7: td_id}, "nomes": {...}}"""
    import tomllib

    with open(RAIZ / cfg["territorios"]["metadados"], "rb") as f:
        meta = tomllib.load(f)
    base = {"habilitado": False, "justificativa": meta.get("justificativa_desabilitado", ""),
            "referencia_legal": meta.get("referencia_legal", ""), "fonte_url": meta.get("fonte_url", ""),
            "data_consulta": meta.get("data_consulta", ""), "mapa": {}, "nomes": {}}
    if not meta.get("verificado") or not municipios:
        return base
    with open(RAIZ / cfg["territorios"]["arquivo"], encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    validos = {m["codigo_ibge"] for m in municipios}
    mapa: dict[str, str] = {}
    nomes: dict[str, str] = {}
    for ln in linhas:
        c7 = ln["codigo_ibge"].strip()
        if c7 not in validos:
            raise FalhaPipeline(f"Território: código IBGE inexistente {c7}")
        if c7 in mapa:
            raise FalhaPipeline(f"Território: município {c7} associado mais de uma vez")
        mapa[c7] = ln["territorio_id"].strip()
        nomes[ln["territorio_id"].strip()] = ln["territorio_nome"].strip()
    if set(mapa) != validos:
        raise FalhaPipeline(f"Território: {len(validos - set(mapa))} municípios sem território")
    if not meta.get("fonte_url") or not meta.get("data_consulta"):
        raise FalhaPipeline("Território: informe fonte_url e data_consulta nos metadados")
    base.update({"habilitado": True, "justificativa": "", "mapa": mapa, "nomes": nomes})
    return base


def escrever_csv(caminho: Path, campos: list[str], linhas: list[dict[str, Any]]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".csv.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos, lineterminator="\n")
        w.writeheader()
        for ln in linhas:
            w.writerow({k: ln.get(k, "") for k in campos})
    os.replace(tmp, caminho)


def geometria_disponivel(cam: Caminhos) -> bool:
    meta = ler_json(cam.geo / "municipios_pi.meta.json")
    return bool(meta) and (cam.geo / "municipios_pi.geojson").exists()
