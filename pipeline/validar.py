"""Validação do lote publicado: esquema, chaves, cobertura, unidades,
duplicatas e regras de totalização. Também reconcilia os totais estaduais
com a tabela oficial registrada em config/reconciliacao_oficial.csv."""
from __future__ import annotations

import csv
from typing import Any

import duckdb

from .common import RAIZ, Caminhos, ler_json, sequencia_competencias


class Relatorio:
    def __init__(self) -> None:
        self.itens: list[dict[str, str]] = []
        self.reconciliacao: list[dict[str, Any]] = []

    def ok(self, nome: str, detalhe: str = "") -> None:
        self.itens.append({"verificacao": nome, "resultado": "aprovado", "detalhe": detalhe})

    def falha(self, nome: str, detalhe: str) -> None:
        self.itens.append({"verificacao": nome, "resultado": "reprovado", "detalhe": detalhe})

    def aviso(self, nome: str, detalhe: str) -> None:
        self.itens.append({"verificacao": nome, "resultado": "aviso", "detalhe": detalhe})

    def checar(self, nome: str, cond: bool, detalhe_ok: str, detalhe_falha: str) -> None:
        (self.ok(nome, detalhe_ok) if cond else self.falha(nome, detalhe_falha))

    @property
    def aprovado(self) -> bool:
        return all(i["resultado"] != "reprovado" for i in self.itens)


def validar(cfg: dict[str, Any], cam: Caminhos) -> Relatorio:
    r = Relatorio()
    pub = cam.publico
    esperados = int(cfg["projeto"]["municipios_esperados"])
    muns = ler_json(pub / "ref" / "municipios.json", [])
    if muns:
        c7s = [m["c7"] for m in muns]
        r.checar("municipios.cobertura", len(c7s) == esperados and len(set(c7s)) == len(c7s),
                 f"{len(c7s)} municípios, sem duplicatas", f"{len(c7s)} municípios (esperados {esperados})")
        r.checar("municipios.chave", all(len(c) == 7 and c.isdigit() and c.startswith(str(cfg['projeto']['uf_codigo'])) for c in c7s),
                 "códigos IBGE de 7 dígitos", "códigos fora do padrão")
        geo = ler_json(pub / "geo" / "municipios-pi.geojson")
        if geo:
            g = sorted(f["properties"]["c7"] for f in geo["features"])
            r.checar("geometria.cobertura", g == sorted(c7s), f"{len(g)} feições = lista IBGE",
                     f"{len(g)} feições divergentes da lista")
    else:
        r.aviso("municipios.cobertura", "lista de municípios ainda não coletada")

    serie = ler_json(pub / "caged" / "serie-estado.json")
    if not serie:
        r.aviso("caged.disponibilidade", "sem dados do Novo Caged publicados")
        return r

    comps = serie["comps"]
    r.checar("caged.competencias_continuas", comps == sequencia_competencias(comps[0], comps[-1]),
             f"{comps[0]}–{comps[-1]} ({len(comps)} competências)", "há lacunas na série")
    for nome in ("com_ajustes", "sem_ajustes"):
        s = serie[nome]
        tam = all(len(s[k]) == len(comps) for k in ("adm", "desl", "saldo"))
        saldo = all(a - d == x for a, d, x in zip(s["adm"], s["desl"], s["saldo"]))
        neg = all(a >= 0 and d >= 0 for a, d in zip(s["adm"], s["desl"]))
        r.checar(f"caged.{nome}.esquema", tam, "vetores do tamanho da série", "tamanhos divergentes")
        r.checar(f"caged.{nome}.saldo", saldo, "saldo = admissões − desligamentos", "saldo inconsistente")
        r.checar(f"caged.{nome}.unidade", neg, "contagens não negativas (movimentações)", "contagem negativa")

    ms = ler_json(pub / "caged" / "serie-municipios.json")
    ign = serie.get("municipio_nao_identificado", [0] * len(comps))
    tot_ok = True
    for i in range(len(comps)):
        soma = sum(v[i][0] + v[i][1] for v in ms["mun"].values()) + ign[i]
        if soma != serie["com_ajustes"]["adm"][i] + serie["com_ajustes"]["desl"][i]:
            tot_ok = False
    r.checar("caged.totalizacao_municipal", tot_ok, "Σ municípios + não identificados = total estadual",
             "soma municipal diverge do total estadual")
    if muns:
        r.checar("caged.chaves_municipais", set(ms["mun"]) <= {m["c7"] for m in muns},
                 "todas as chaves são municípios do PI", "chave municipal desconhecida")
    if sum(ign):
        r.aviso("caged.municipio_nao_identificado", f"{sum(ign)} movimentações sem município válido (incluídas no total estadual)")

    per_ok = True
    for i, c in enumerate(comps):
        p = ler_json(pub / "caged" / "periodo" / f"{c}.json")
        if not p:
            per_ok = False
            continue
        for c7, temas in p["m"].items():
            tot = temas.get("_", [0, 0])
            soma_t = [sum(v[0] for k, v in temas.items() if k != "_"), sum(v[1] for k, v in temas.items() if k != "_")]
            if soma_t != tot or tot != ms["mun"][c7][i]:
                per_ok = False
    r.checar("caged.totalizacao_setorial", per_ok, "Σ seções = total por município e período", "inconsistência por seção")

    det = ler_json(pub / "caged" / "detalhe" / "pi-setores.json")
    if det:
        somas = [[0, 0] for _ in comps]
        for ci, _, _, a, d in det["rows"]:
            somas[ci][0] += a
            somas[ci][1] += d
        esperado = [[a, d] for a, d in zip(serie["com_ajustes"]["adm"], serie["com_ajustes"]["desl"])]
        r.checar("caged.totalizacao_detalhe", somas == esperado, "detalhe setorial fecha com o total", "detalhe não fecha")

    # Duplicatas no warehouse
    arquivos = sorted(cam.warehouse.glob("caged_*.parquet"))
    if arquivos:
        con = duckdb.connect()
        dup = con.execute(f"""SELECT count(*) - count(DISTINCT (tipo, comp_arquivo, comp_mov, mun6, secao, divisao, cbo))
                             FROM read_parquet({[a.as_posix() for a in arquivos]})""").fetchone()[0]
        con.close()
        r.checar("warehouse.duplicatas", dup == 0, "nenhuma chave duplicada", f"{dup} chaves duplicadas")

    reconciliar(serie, r)
    return r


def reconciliar(serie: dict[str, Any], r: Relatorio) -> list[dict[str, Any]]:
    caminho = RAIZ / "config" / "reconciliacao_oficial.csv"
    linhas = list(csv.DictReader(open(caminho, encoding="utf-8"))) if caminho.exists() else []
    idx = {c: i for i, c in enumerate(serie["comps"])}
    resultados = []
    for ln in linhas:
        c = ln["competencia"].strip()
        nome = ln["serie"].strip() or "sem_ajustes"
        if c not in idx or nome not in ("sem_ajustes", "com_ajustes"):
            continue
        i = idx[c]
        s = serie[nome]
        dif = {k: s[k2][i] - int(ln[k]) for k, k2 in (("admissoes", "adm"), ("desligamentos", "desl"), ("saldo", "saldo"))}
        res = {"competencia": c, "serie": nome, "versao_publicacao": ln["versao_publicacao"],
               "fonte_url": ln["fonte_url"], "diferencas": dif}
        resultados.append(res)
        detalhe = f"{c} ({nome}, {ln['versao_publicacao']}): diferenças {dif}"
        (r.ok if not any(dif.values()) else r.aviso)("reconciliacao." + c, detalhe)
    if not resultados:
        r.aviso("reconciliacao", "nenhuma publicação oficial registrada em config/reconciliacao_oficial.csv para as competências publicadas")
    r.reconciliacao = resultados
    return resultados
