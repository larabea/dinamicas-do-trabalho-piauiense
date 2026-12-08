"""Testes do pipeline com o espelho sintético: carga, validação, idempotência,
revisão de arquivo, ausência de novidades e falha preservando a versão pública."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from conftest import copiar_repo, rodar
from pipeline.common import deslocar_competencia, normalizar_nome, sequencia_competencias


def hashes(pasta: Path, ignorar=("meta/manifest.json",)) -> dict[str, str]:
    return {str(p.relative_to(pasta)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(pasta.rglob("*")) if p.is_file() and str(p.relative_to(pasta)) not in ignorar
            and not p.name.startswith("_indice")}


def test_utilidades():
    assert normalizar_nome("﻿CompetênciaMov ") == "competenciamov"
    assert normalizar_nome("cbo2002ocupação") == "cbo2002ocupacao"
    assert deslocar_competencia("202401", -1) == "202312"
    assert deslocar_competencia("202312", 13) == "202501"
    assert sequencia_competencias("202411", "202502") == ["202411", "202412", "202501", "202502"]


def test_carga_completa(repo_teste):
    m = json.loads((repo_teste / "public/data/meta/manifest.json").read_text(encoding="utf-8"))
    assert m["ambiente"] == "teste-sintetico"
    assert m["validacao"]["resultado"] == "aprovado"
    assert m["modulos"]["caged"]["competencias"] == 24
    assert m["modulos"]["caged"]["competencia_mais_recente"] == "202512"
    assert m["modulos"]["territorios"]["status"] == "desabilitado"
    serie = json.loads((repo_teste / "public/data/caged/serie-estado.json").read_text(encoding="utf-8"))
    # com ajustes ≠ sem ajustes quando há declarações fora do prazo e exclusões
    assert serie["com_ajustes"]["adm"] != serie["sem_ajustes"]["adm"]
    exp = json.loads((repo_teste / "public/data/ocupacoes/pi.json").read_text(encoding="utf-8"))
    assert exp["janela_completa"] is True
    for item in exp["temas"]["_"]:
        assert item["adm12"] + item["desl12"] >= exp["minimo_movimentacoes"]
        if item["taxa_status"] == "suprimido":
            assert item["taxa"] is None and item["adm12_ant"] < exp["base_minima_taxa"]
    # registros de outra UF no espelho não entram
    idx = json.loads((repo_teste / "data/warehouse/_indice.json").read_text(encoding="utf-8"))
    assert all(v["municipios_fora_da_lista"] == [] for v in idx.values())


def test_validar_cli(repo_teste, env_teste):
    r = rodar(repo_teste, "validar", env=env_teste)
    assert "reprovado" not in r.stdout


def test_idempotencia_e_sem_novidades(repo_teste, env_teste, tmp_path):
    antes_pub = hashes(repo_teste / "public/data")
    antes_wh = hashes(repo_teste / "data/warehouse")
    r = rodar(repo_teste, "atualizar", env=env_teste)
    assert json.loads((repo_teste / "build/resultado.json").read_text())["status"] == "sem_novidades"
    rodar(repo_teste, "atualizar", "--forcar", "--max", "30", env=env_teste)
    rodar(repo_teste, "promover", env=env_teste)
    assert hashes(repo_teste / "public/data") == antes_pub
    assert hashes(repo_teste / "data/warehouse") == antes_wh


def test_revisao_de_arquivo(tmp_path, espelho, env_teste):
    repo = copiar_repo(tmp_path)
    rodar(repo, "atualizar", "--max", "30", env=env_teste)
    rodar(repo, "promover", env=env_teste)
    # republica um arquivo FOR com conteúdo diferente (revisão na fonte)
    novo = tmp_path / "espelho2"
    shutil.copytree(espelho, novo)
    origem = novo / "ftp/pdet/microdados/NOVO CAGED/2025/202512/CAGEDFOR202512.7z"
    import py7zr
    tmpd = tmp_path / "x"
    with py7zr.SevenZipFile(origem) as z:
        z.extractall(tmpd)
    txt = next(tmpd.rglob("*.txt"))
    linhas = txt.read_text(encoding="utf-8").splitlines()
    txt.write_text("\n".join(linhas[:-3]) + "\n", encoding="utf-8")  # remove 3 registros
    origem.unlink()
    with py7zr.SevenZipFile(origem, "w") as z:
        z.write(txt, arcname=txt.name)
    env = dict(env_teste, DTP_FONTE_LOCAL=str(novo / "ftp"))
    rodar(repo, "atualizar", env=env)
    res = json.loads((repo / "build/resultado.json").read_text())
    assert res["status"] == "atualizado"
    assert res["arquivos_processados"] == ["CAGEDFOR202512.7z"]


def test_falha_preserva_ultima_versao(repo_teste, espelho, env_teste, tmp_path):
    antes = hashes(repo_teste / "public/data", ignorar=())
    quebrado = tmp_path / "quebrado"
    shutil.copytree(espelho, quebrado)
    nova = quebrado / "ftp/pdet/microdados/NOVO CAGED/2026/202601"
    nova.mkdir(parents=True)
    (nova / "CAGEDMOV202601.7z").write_bytes(b"arquivo corrompido")
    env = dict(env_teste, DTP_FONTE_LOCAL=str(quebrado / "ftp"))
    r = rodar(repo_teste, "atualizar", env=env, ok=False)
    assert r.returncode == 1
    assert json.loads((repo_teste / "build/resultado.json").read_text())["status"] == "falha"
    assert rodar(repo_teste, "promover", env=env, ok=False).returncode == 1
    assert hashes(repo_teste / "public/data", ignorar=()) == antes


def test_fonte_fora_do_ar(repo_teste, env_teste, tmp_path):
    antes = hashes(repo_teste / "public/data", ignorar=())
    env = dict(env_teste, DTP_FONTE_LOCAL=str(tmp_path / "inexistente"), DTP_IBGE_LOCAL=str(tmp_path / "inexistente"))
    r = rodar(repo_teste, "atualizar", env=env, ok=False)
    assert r.returncode == 1
    assert hashes(repo_teste / "public/data", ignorar=()) == antes


def test_territorios_incompletos_sao_rejeitados(repo_teste, env_teste, tmp_path):
    import csv
    from pipeline import geo
    from pipeline.common import FalhaPipeline
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    (cfg_dir / "td.toml").write_text('verificado = true\nfonte_url = "x"\ndata_consulta = "2026-01-01"\n', encoding="utf-8")
    muns = list(csv.DictReader(open(repo_teste / "data/ref/municipios_pi.csv", encoding="utf-8")))
    with open(cfg_dir / "td.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["codigo_ibge", "municipio", "territorio_id", "territorio_nome"])
        for m in muns[:-1]:  # falta um município
            w.writerow([m["codigo_ibge"], m["nome"], "1", "Território 1"])
    cfg = {"territorios": {"metadados": str(cfg_dir / "td.toml"), "arquivo": str(cfg_dir / "td.csv")}}
    with pytest.raises(FalhaPipeline):
        geo.carregar_territorios(cfg, muns)
