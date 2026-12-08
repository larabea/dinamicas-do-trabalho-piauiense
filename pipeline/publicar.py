"""Gera os arquivos agregados publicados em public/data/ a partir do warehouse.

Regra de ajuste (ver docs/metodologia.md):
- Série "com ajustes" (vigente) para a competência da movimentação M:
    MOV(M) + Σ FOR(D) com competênciamov = M − Σ EXC(D) com competênciamov = M,
  para todas as competências de divulgação D já processadas.
- Série "sem ajustes" (como divulgada no mês): somente MOV(M).
"""
from __future__ import annotations

import shutil
from collections import defaultdict
from typing import Any

import duckdb

from .codigos import carregar_tabela
from .common import (LOG, Caminhos, FalhaPipeline, deslocar_competencia, escrever_json,
                     sequencia_competencias)
from .geo import carregar_municipios, carregar_territorios

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


def fmt(v: int) -> str:
    """Número com sinal e separador de milhar brasileiro: 1234 -> +1.234."""
    return f"{v:+,}".replace(",", ".")


def rotulo(c: str) -> str:
    return f"{MESES[int(c[4:]) - 1]} de {c[:4]}"


def _carregar(cam: Caminhos) -> tuple[list[str], list[tuple], str]:
    arquivos = sorted(cam.warehouse.glob("caged_*.parquet"))
    if not arquivos:
        return [], [], ""
    con = duckdb.connect()
    con.execute(f"CREATE VIEW w AS SELECT * FROM read_parquet({[a.as_posix() for a in arquivos]})")
    comps_mov = [r[0] for r in con.execute(
        "SELECT DISTINCT comp_arquivo FROM w WHERE tipo='MOV' ORDER BY 1").fetchall()]
    ultimo_dec = con.execute("SELECT max(comp_arquivo) FROM w").fetchone()[0]
    if not comps_mov:
        return [], [], ""
    inicio = comps_mov[0]
    linhas = con.execute("""
        SELECT comp_mov, mun6, secao, divisao, cbo,
               sum(CASE WHEN tipo='EXC' THEN -adm ELSE adm END)::INTEGER AS adm,
               sum(CASE WHEN tipo='EXC' THEN -desl ELSE desl END)::INTEGER AS desl,
               sum(CASE WHEN tipo='MOV' AND comp_arquivo = comp_mov THEN adm ELSE 0 END)::INTEGER AS adm_sa,
               sum(CASE WHEN tipo='MOV' AND comp_arquivo = comp_mov THEN desl ELSE 0 END)::INTEGER AS desl_sa
        FROM w WHERE comp_mov >= ? GROUP BY ALL ORDER BY ALL
    """, [inicio]).fetchall()
    con.close()
    comps = sequencia_competencias(inicio, comps_mov[-1])
    faltantes = sorted(set(comps) - set(comps_mov))
    if faltantes:
        raise FalhaPipeline(f"Competências sem arquivo MOV na janela: {faltantes}")
    return comps, linhas, ultimo_dec


def publicar(cfg: dict[str, Any], cam: Caminhos) -> dict[str, Any]:
    pub = cam.publico
    municipios = carregar_municipios(cam)
    conv = {m["codigo_6"]: m["codigo_ibge"] for m in municipios}
    nomes = {m["codigo_ibge"]: m["nome"] for m in municipios}
    territorios = carregar_territorios(cfg, municipios)

    # Referências
    escrever_json(pub / "ref" / "municipios.json", [
        {"c7": m["codigo_ibge"], "c6": m["codigo_6"], "nome": m["nome"],
         "td": territorios["mapa"].get(m["codigo_ibge"])} for m in municipios])
    escrever_json(pub / "ref" / "territorios.json", {
        "habilitado": territorios["habilitado"], "justificativa": territorios["justificativa"],
        "referencia_legal": territorios.get("referencia_legal", ""), "fonte_url": territorios.get("fonte_url", ""),
        "data_consulta": territorios.get("data_consulta", ""),
        "territorios": [{"id": k, "nome": v} for k, v in sorted(territorios["nomes"].items())]})
    geo_src = cam.geo / "municipios_pi.geojson"
    if geo_src.exists():
        (pub / "geo").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(geo_src, pub / "geo" / "municipios-pi.geojson")

    comps, linhas, ultimo_dec = _carregar(cam)
    if not comps:
        LOG.info("Nenhum dado do Novo Caged processado ainda; publicando apenas referências.")
        return {"caged": None}

    idx = {c: i for i, c in enumerate(comps)}
    n = len(comps)
    secoes = carregar_tabela(cam, "cnae_secoes")
    divisoes = carregar_tabela(cam, "cnae_divisoes")
    cbos = carregar_tabela(cam, "cbo_ocupacoes")

    # Estruturas em memória
    estado = {"adm": [0] * n, "desl": [0] * n, "adm_sa": [0] * n, "desl_sa": [0] * n}
    mun_serie: dict[str, list[list[int]]] = {}
    # período → escopo-município → tema → [adm, desl]
    per_mun: dict[int, dict[str, dict[str, list[int]]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0, 0])))
    # escopo → (ci, secao, divisao) → [adm, desl]
    setores: dict[str, dict[tuple, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    ocup: dict[str, dict[tuple, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    ignorados = defaultdict(int)
    cbos_presentes: set[str] = set()
    divs_presentes: set[str] = set()

    for comp_mov, mun6, secao, divisao, cbo, adm, desl, adm_sa, desl_sa in linhas:
        if comp_mov not in idx:
            continue
        ci = idx[comp_mov]
        estado["adm"][ci] += adm
        estado["desl"][ci] += desl
        estado["adm_sa"][ci] += adm_sa
        estado["desl_sa"][ci] += desl_sa
        c7 = conv.get(mun6)
        escopos = ["pi"]
        if c7 is None:
            ignorados[comp_mov] += adm + desl
        else:
            escopos.append(c7)
            td = territorios["mapa"].get(c7)
            if td:
                escopos.append(f"td-{td}")
            s = mun_serie.setdefault(c7, [[0, 0] for _ in range(n)])
            s[ci][0] += adm
            s[ci][1] += desl
            for tema in ("_", secao):
                v = per_mun[ci][c7][tema]
                v[0] += adm
                v[1] += desl
        cbos_presentes.add(cbo)
        divs_presentes.add(divisao)
        for e in escopos:
            v = setores[e][(ci, secao, divisao)]
            v[0] += adm
            v[1] += desl
            o = ocup[e][(ci, cbo, secao)]
            o[0] += adm
            o[1] += desl

    for c7 in nomes:
        mun_serie.setdefault(c7, [[0, 0] for _ in range(n)])

    # ---- série estadual
    escrever_json(pub / "caged" / "serie-estado.json", {
        "comps": comps, "ajustes_declarados_ate": ultimo_dec,
        "com_ajustes": {"adm": estado["adm"], "desl": estado["desl"],
                        "saldo": [a - d for a, d in zip(estado["adm"], estado["desl"])]},
        "sem_ajustes": {"adm": estado["adm_sa"], "desl": estado["desl_sa"],
                        "saldo": [a - d for a, d in zip(estado["adm_sa"], estado["desl_sa"])]},
        "municipio_nao_identificado": [ignorados.get(c, 0) for c in comps],
    })
    escrever_json(pub / "caged" / "serie-municipios.json", {
        "comps": comps, "mun": {k: v for k, v in sorted(mun_serie.items())}})

    # ---- arquivos por período (mês, acumulado 12 meses e 12 meses anteriores)
    for ci, c in enumerate(comps):
        def soma(janela: range) -> dict[str, dict[str, list[int]]] | None:
            if janela.start < 0:
                return None
            out: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
            for k in janela:
                for c7, temas in per_mun.get(k, {}).items():
                    for t, (a, d) in temas.items():
                        out[c7][t][0] += a
                        out[c7][t][1] += d
            return {k: dict(v) for k, v in out.items()}

        mes = {k: dict(v) for k, v in per_mun.get(ci, {}).items()}
        escrever_json(pub / "caged" / "periodo" / f"{c}.json", {
            "comp": c, "m": mes,
            "a12": soma(range(ci - 11, ci + 1)),
            "p12": soma(range(ci - 23, ci - 11)),
        })

    # ---- detalhes por escopo e tema (setores / ocupações)
    for e, d in setores.items():
        escrever_json(pub / "caged" / "detalhe" / f"{e}-setores.json", {
            "comps": comps, "campos": ["ci", "secao", "divisao", "adm", "desl"],
            "rows": [[k[0], k[1], k[2], v[0], v[1]] for k, v in sorted(d.items()) if v != [0, 0]]})
    for e, d in ocup.items():
        escrever_json(pub / "caged" / "detalhe" / f"{e}-ocupacoes.json", {
            "comps": comps, "campos": ["ci", "cbo", "secao", "adm", "desl"],
            "rows": [[k[0], k[1], k[2], v[0], v[1]] for k, v in sorted(d.items()) if v != [0, 0]]})

    # ---- ocupações em expansão (pré-calculado e documentado)
    oc = cfg["ocupacoes"]
    for e, d in ocup.items():
        minimo = (oc["minimo_movimentacoes_ranking_estado"] if e == "pi" else
                  oc["minimo_movimentacoes_ranking_territorio"] if e.startswith("td-") else
                  oc["minimo_movimentacoes_ranking_municipio"])
        escrever_json(pub / "ocupacoes" / f"{e}.json",
                      expansao(d, comps, minimo, oc["base_minima_taxa"],
                               ocup if e == "pi" or e.startswith("td-") else None, e,
                               oc["municipios_concentracao"], territorios))

    # ---- códigos presentes
    escrever_json(pub / "ref" / "codigos.json", {
        "secoes": secoes,
        "divisoes": {k: divisoes.get(k, "") for k in sorted(divs_presentes)},
        "cbo": {k: cbos.get(k, "") for k in sorted(cbos_presentes)},
    })

    destaques = calcular_destaques(comps, estado, mun_serie, setores["pi"], nomes, secoes)
    escrever_json(pub / "meta" / "destaques.json", destaques)
    return {"caged": {"comps": comps, "ajustes_declarados_ate": ultimo_dec,
                      "ignorados": dict(ignorados), "estado": estado}}


def expansao(d: dict[tuple, list[int]], comps: list[str], minimo: int, base_min: int,
             ocup_todos: dict | None, escopo: str, n_conc: int, territorios: dict) -> dict[str, Any]:
    n = len(comps)
    fim = n - 1
    janela_ok = n >= 24
    # cbo/tema → vetor mensal de admissões e desligamentos
    serie: dict[tuple[str, str], list[list[int]]] = {}
    for (ci, cbo, secao), (a, dd) in d.items():
        for tema in ("_", secao):
            s = serie.setdefault((cbo, tema), [[0, 0] for _ in range(n)])
            s[ci][0] += a
            s[ci][1] += dd
    # concentração municipal (somente para escopo estadual / territorial)
    conc: dict[tuple[str, str], list[tuple[str, int]]] = defaultdict(list)
    if ocup_todos is not None and n >= 12:
        for e2, d2 in ocup_todos.items():
            if not (len(e2) == 7 and e2.isdigit()):
                continue
            if escopo.startswith("td-") and f"td-{territorios['mapa'].get(e2)}" != escopo:
                continue
            acum: dict[tuple[str, str], int] = defaultdict(int)
            for (ci, cbo, secao), (a, _) in d2.items():
                if ci > fim - 12:
                    acum[(cbo, "_")] += a
                    acum[(cbo, secao)] += a
            for k, v in acum.items():
                if v > 0:
                    conc[k].append((e2, v))
    temas: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if n >= 12:
        for (cbo, tema), s in serie.items():
            adm12 = sum(s[k][0] for k in range(n - 12, n))
            desl12 = sum(s[k][1] for k in range(n - 12, n))
            if adm12 + desl12 < minimo:
                continue
            item: dict[str, Any] = {"cbo": cbo, "adm12": adm12, "desl12": desl12, "saldo12": adm12 - desl12}
            if janela_ok:
                ant = sum(s[k][0] for k in range(n - 24, n - 12))
                item["adm12_ant"] = ant
                item["var_abs"] = adm12 - ant
                item["taxa"] = round((adm12 / ant - 1) * 100, 1) if ant >= base_min else None
                item["taxa_status"] = "ok" if ant >= base_min else "suprimido"
                item["meses_crescimento"] = sum(1 for k in range(n - 12, n) if s[k][0] > s[k - 12][0])
                item["meses_comparados"] = 12
            else:
                item["meses_comparados"] = max(0, n - 12)
                item["meses_crescimento"] = sum(1 for k in range(12, n) if s[k][0] > s[k - 12][0]) if n > 12 else None
            if (cbo, tema) in conc:
                lst = sorted(conc[(cbo, tema)], key=lambda x: (-x[1], x[0]))
                tot = sum(v for _, v in lst)
                item["concentracao"] = [[c7, v, round(v / tot * 100, 1)] for c7, v in lst[:n_conc]]
            temas[tema].append(item)
    for tema, lst in temas.items():
        if janela_ok:
            lst.sort(key=lambda x: (-(x.get("var_abs") or 0), x["cbo"]))
        else:
            lst.sort(key=lambda x: (-x["adm12"], x["cbo"]))
    return {"comp_final": comps[-1], "janela_meses": n, "janela_completa": janela_ok,
            "periodo_atual": [comps[max(0, n - 12)], comps[-1]],
            "periodo_anterior": [comps[n - 24], comps[n - 13]] if janela_ok else None,
            "minimo_movimentacoes": minimo, "base_minima_taxa": base_min,
            "temas": {k: v for k, v in sorted(temas.items())}}


def calcular_destaques(comps, estado, mun_serie, setores_pi, nomes, secoes) -> dict[str, Any]:
    n = len(comps)
    c = comps[-1]
    ref = n - 13 if n >= 13 else n - 2
    if ref < 0:
        return {"comp": c, "itens": []}
    cref = comps[ref]
    tipo_cmp = "mesmo mês do ano anterior" if n >= 13 else "mês anterior"
    itens = []
    s_atual = estado["adm"][-1] - estado["desl"][-1]
    s_ref = estado["adm"][ref] - estado["desl"][ref]
    itens.append({
        "periodo": c, "territorio": "Piauí", "indicador": "Saldo do emprego formal (movimentações)",
        "valor": s_atual, "comparacao": {"periodo": cref, "tipo": tipo_cmp, "valor": s_ref, "diferenca": s_atual - s_ref},
        "texto": f"Saldo de {fmt(s_atual)} movimentações em {rotulo(c)}, ante {fmt(s_ref)} em {rotulo(cref)} ({tipo_cmp})."})
    if mun_serie:
        melhor = max(mun_serie.items(), key=lambda kv: (kv[1][-1][0] - kv[1][-1][1], kv[0]))
        c7, s = melhor
        v, vr = s[-1][0] - s[-1][1], s[ref][0] - s[ref][1]
        itens.append({
            "periodo": c, "territorio": nomes.get(c7, c7), "c7": c7, "indicador": "Maior saldo municipal",
            "valor": v, "comparacao": {"periodo": cref, "tipo": tipo_cmp, "valor": vr, "diferenca": v - vr},
            "texto": f"{nomes.get(c7, c7)} registrou o maior saldo municipal em {rotulo(c)}: {fmt(v)}, ante {fmt(vr)} em {rotulo(cref)}."})
    por_sec: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for (ci, sec, _), (a, d) in setores_pi.items():
        if ci == n - 1:
            por_sec[sec][0] += a - d
        elif ci == ref:
            por_sec[sec][1] += a - d
    if por_sec:
        sec, (va, vr) = max(por_sec.items(), key=lambda kv: (abs(kv[1][0] - kv[1][1]), kv[0]))
        nome = secoes.get(sec, f"Seção {sec}")
        itens.append({
            "periodo": c, "territorio": "Piauí", "indicador": "Variação do saldo por seção CNAE", "secao": sec,
            "valor": va, "comparacao": {"periodo": cref, "tipo": tipo_cmp, "valor": vr, "diferenca": va - vr},
            "texto": f"A seção {sec} ({nome}) teve a maior variação de saldo: {fmt(va)} em {rotulo(c)}, ante {fmt(vr)} em {rotulo(cref)} (diferença de {fmt(va - vr)})."})
    return {"comp": c, "itens": itens[:3]}
