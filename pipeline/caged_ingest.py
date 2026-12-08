"""Leitura, filtragem (UF = Piauí), validação e agregação dos arquivos do Novo Caged.

Cada arquivo oficial (CAGEDMOV/FOR/EXC de uma competência de divulgação) gera um
Parquet agregado em data/warehouse/, com uma linha por combinação de:
tipo, competência do arquivo (divulgação), competência da movimentação,
município (6 dígitos, como na fonte), seção CNAE, divisão CNAE e CBO 2002.

O processamento é determinístico: a mesma versão do arquivo gera o mesmo
Parquet (ordenação total, sem carimbos de data). Reprocessar substitui o
arquivo correspondente, nunca acrescenta — não há duplicação de registros.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import duckdb

from .common import LOG, Caminhos, FalhaPipeline, normalizar_nome


def extrair_7z(arquivo: Path, destino: Path) -> Path:
    """Extrai o único .txt do pacote; usa 7z do sistema ou py7zr como alternativa."""
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    exe = shutil.which("7z") or shutil.which("7za")
    if exe:
        subprocess.run([exe, "e", "-y", f"-o{destino}", str(arquivo)], check=True, capture_output=True)
    else:
        import py7zr

        with py7zr.SevenZipFile(arquivo, "r") as z:
            z.extractall(path=destino)
    txts = [p for p in destino.rglob("*") if p.is_file() and p.suffix.lower() == ".txt"]
    if len(txts) != 1:
        raise FalhaPipeline(f"{arquivo.name}: esperado 1 arquivo .txt, encontrados {len(txts)}")
    return txts[0]


def mapear_colunas(txt: Path, cfg: dict[str, Any]) -> dict[str, str]:
    with open(txt, encoding=cfg["caged"]["codificacao"], errors="strict") as f:
        cabecalho = f.readline().rstrip("\r\n")
    originais = cabecalho.split(cfg["caged"]["delimitador"])
    mapa = {normalizar_nome(c): c.strip().lstrip("﻿") for c in originais}
    faltam = [c for c in cfg["caged"]["colunas_obrigatorias"]["todos"] if c not in mapa]
    if faltam:
        raise FalhaPipeline(f"{txt.name}: colunas obrigatórias ausentes no leiaute: {faltam}")
    return mapa


def _q(nome: str) -> str:
    return '"' + nome.replace('"', '""') + '"'


def agregar_arquivo(arquivo_7z: Path, tipo: str, comp_arquivo: str, cfg: dict[str, Any],
                    cam: Caminhos, municipios6: set[str]) -> dict[str, Any]:
    trabalho = cam.cache / "extraido" / arquivo_7z.stem
    txt = extrair_7z(arquivo_7z, trabalho)
    try:
        col = mapear_colunas(txt, cfg)
        uf = str(cfg["projeto"]["uf_codigo"])
        con = duckdb.connect()
        con.execute("SET threads TO 4")
        con.execute(f"""
            CREATE TEMP TABLE bruto AS
            SELECT trim({_q(col['competenciamov'])})            AS comp_mov,
                   lpad(trim({_q(col['municipio'])}), 6, '0')     AS mun6,
                   upper(trim({_q(col['secao'])}))                AS secao,
                   substr(lpad(trim({_q(col['subclasse'])}), 7, '0'), 1, 2) AS divisao,
                   lpad(trim({_q(col['cbo2002ocupacao'])}), 6, '0') AS cbo,
                   TRY_CAST(trim({_q(col['saldomovimentacao'])}) AS INTEGER) AS saldo
            FROM read_csv(?, delim=?, header=true, all_varchar=true, quote='', escape='',
                          encoding='utf-8', strict_mode=false)
            WHERE trim({_q(col['uf'])}) = ?
        """, [str(txt), cfg["caged"]["delimitador"], uf])

        total = con.execute("SELECT count(*) FROM bruto").fetchone()[0]
        saldo_invalido = con.execute(
            "SELECT count(*) FROM bruto WHERE saldo IS NULL OR saldo NOT IN (1, -1)").fetchone()[0]
        comp_invalida = con.execute(
            "SELECT count(*) FROM bruto WHERE NOT regexp_full_match(comp_mov, '20[0-9]{2}(0[1-9]|1[0-2])')"
        ).fetchone()[0]
        muns = {r[0] for r in con.execute("SELECT DISTINCT mun6 FROM bruto").fetchall()}
        mun_fora = sorted(muns - municipios6)
        if saldo_invalido:
            raise FalhaPipeline(f"{arquivo_7z.name}: {saldo_invalido} registros com saldomovimentação fora de ±1")
        if comp_invalida:
            raise FalhaPipeline(f"{arquivo_7z.name}: {comp_invalida} registros com competênciamov inválida")
        # Coerência entre tipo de arquivo e competência da movimentação
        if tipo == "MOV":
            incoerentes = con.execute("SELECT count(*) FROM bruto WHERE comp_mov <> ?", [comp_arquivo]).fetchone()[0]
        else:
            incoerentes = con.execute("SELECT count(*) FROM bruto WHERE comp_mov > ?", [comp_arquivo]).fetchone()[0]

        destino = cam.warehouse / f"caged_{tipo.lower()}_{comp_arquivo}.parquet"
        tmp = destino.with_suffix(".parquet.tmp")
        con.execute(f"""
            COPY (
              SELECT ?::VARCHAR AS tipo, ?::VARCHAR AS comp_arquivo, comp_mov, mun6, secao, divisao, cbo,
                     sum(CASE WHEN saldo = 1 THEN 1 ELSE 0 END)::INTEGER  AS adm,
                     sum(CASE WHEN saldo = -1 THEN 1 ELSE 0 END)::INTEGER AS desl
              FROM bruto GROUP BY ALL ORDER BY comp_mov, mun6, secao, divisao, cbo
            ) TO '{tmp.as_posix()}' (FORMAT parquet, COMPRESSION zstd)
        """, [tipo, comp_arquivo])
        tmp.replace(destino)
        linhas = con.execute(f"SELECT count(*), sum(adm), sum(desl) FROM '{destino.as_posix()}'").fetchone()
        con.close()
        if int(linhas[1] or 0) + int(linhas[2] or 0) != total:
            raise FalhaPipeline(f"{arquivo_7z.name}: totalização divergente após agregação")
        resumo = {
            "registros_uf": int(total),
            "linhas_agregadas": int(linhas[0]),
            "admissoes": int(linhas[1] or 0),
            "desligamentos": int(linhas[2] or 0),
            "municipios_fora_da_lista": mun_fora,
            "registros_competencia_incoerente": int(incoerentes),
        }
        LOG.info("%s → %s (%d registros PI)", arquivo_7z.name, destino.name, total)
        return resumo
    finally:
        shutil.rmtree(trabalho, ignore_errors=True)
