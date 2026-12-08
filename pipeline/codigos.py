"""Tabelas de códigos (CNAE 2.0 seções/divisões e CBO 2002) versionadas em data/ref/.

Fonte primária: planilha de leiaute do Novo Caged publicada no FTP do PDET
(tabelas compatíveis com os microdados). Alternativa para CNAE: API CNAE v2 do IBGE.
"""
from __future__ import annotations

import csv
import json
import os
import shutil
from pathlib import Path
from typing import Any

from .common import LOG, Caminhos, agora_iso, baixar_http, escrever_json, normalizar_nome, sha256_arquivo
from .geo import escrever_csv

# nome normalizado da aba → (tabela de saída, largura do código)
ABAS = {"secao": ("cnae_secoes", 1), "cbo2002ocupacao": ("cbo_ocupacoes", 6),
        "subclasse": ("cnae_subclasses", 7)}


def _ler_aba(ws, largura: int) -> list[dict[str, str]]:
    linhas = list(ws.iter_rows(values_only=True))
    inicio = None
    for i, ln in enumerate(linhas):
        if ln and ln[0] is not None and "codigo" in normalizar_nome(str(ln[0])):
            inicio = i + 1
            break
    if inicio is None:
        return []
    out = []
    for ln in linhas[inicio:]:
        if not ln or ln[0] is None or ln[1] is None:
            continue
        cod = str(ln[0]).strip()
        if cod.endswith(".0"):
            cod = cod[:-2]
        cod = cod.zfill(largura) if largura > 1 else cod.upper()
        out.append({"codigo": cod, "descricao": str(ln[1]).strip()})
    return out


def atualizar_tabelas(cfg: dict[str, Any], cam: Caminhos, leiaute: Path | None, origem: str) -> dict[str, Any]:
    """Atualiza as tabelas a partir do leiaute (se houver) e da API CNAE do IBGE."""
    status: dict[str, Any] = {}
    if leiaute and leiaute.exists():
        import openpyxl

        wb = openpyxl.load_workbook(leiaute, read_only=True, data_only=True)
        for ws in wb.worksheets:
            chave = normalizar_nome(ws.title)
            if chave in ABAS:
                tabela, largura = ABAS[chave]
                linhas = _ler_aba(ws, largura)
                if linhas:
                    escrever_csv(cam.ref / f"{tabela}.csv", ["codigo", "descricao"],
                                 sorted(linhas, key=lambda r: r["codigo"]))
                    status[tabela] = {"fonte": "Leiaute Novo Caged (PDET/MTE)", "origem": origem,
                                      "registros": len(linhas), "sha256_leiaute": sha256_arquivo(leiaute),
                                      "coletado_em": agora_iso()}
        wb.close()
    # Divisões CNAE: API do IBGE (o leiaute traz seções e subclasses)
    try:
        local = os.environ.get("DTP_IBGE_LOCAL")
        destino = cam.cache / "ibge" / "cnae_divisoes.json"
        if local:
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(local) / "cnae_divisoes.json", destino)
            url = "local"
        else:
            url = cfg["ibge_cnae"]["url_divisoes"]
            baixar_http(url, destino, cfg)
        with open(destino, encoding="utf-8") as f:
            divs = [{"codigo": str(d["id"]).zfill(2), "descricao": d["descricao"],
                     "secao": d.get("secao", {}).get("id", "")} for d in json.load(f)]
        escrever_csv(cam.ref / "cnae_divisoes.csv", ["codigo", "descricao", "secao"],
                     sorted(divs, key=lambda r: r["codigo"]))
        status["cnae_divisoes"] = {"fonte": "IBGE — API CNAE v2", "origem": url,
                                   "registros": len(divs), "coletado_em": agora_iso()}
        if "cnae_secoes" not in status:
            secs = {}
            for d in json.load(open(destino, encoding="utf-8")):
                s = d.get("secao") or {}
                if s.get("id"):
                    secs[s["id"]] = s.get("descricao", "")
            escrever_csv(cam.ref / "cnae_secoes.csv", ["codigo", "descricao"],
                         [{"codigo": k, "descricao": v} for k, v in sorted(secs.items())])
            status["cnae_secoes"] = {"fonte": "IBGE — API CNAE v2", "origem": url,
                                     "registros": len(secs), "coletado_em": agora_iso()}
    except Exception as exc:  # noqa: BLE001
        LOG.warning("Tabela de divisões CNAE indisponível: %s", exc)
    anterior = json.load(open(cam.ref / "tabelas_codigos.meta.json", encoding="utf-8")) \
        if (cam.ref / "tabelas_codigos.meta.json").exists() else {}
    anterior.update(status)
    escrever_json(cam.ref / "tabelas_codigos.meta.json", anterior, compacto=False)
    return anterior


def carregar_tabela(cam: Caminhos, nome: str) -> dict[str, str]:
    p = cam.ref / f"{nome}.csv"
    if not p.exists():
        return {}
    with open(p, encoding="utf-8", newline="") as f:
        return {r["codigo"]: r["descricao"] for r in csv.DictReader(f)}
