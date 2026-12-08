"""Fixtures dos testes.

Tudo roda numa CÓPIA temporária do repositório, alimentada por um espelho
SINTÉTICO das fontes (tests/fixtures/gerar_sintetico.py). Nada aqui altera
data/ ou public/data/ do repositório real.
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
IGNORAR = shutil.ignore_patterns("node_modules", "dist", "build", ".cache", ".git", ".astro", "__pycache__", ".pytest_cache")


def rodar(repo: Path, *args: str, env: dict | None = None, ok: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run([sys.executable, "-m", "pipeline.run", *args], cwd=repo, env=env,
                       capture_output=True, text=True)
    if ok and r.returncode != 0:
        raise AssertionError(f"pipeline {args} falhou:\n{r.stdout}\n{r.stderr}")
    return r


@pytest.fixture(scope="session")
def espelho(tmp_path_factory) -> Path:
    destino = tmp_path_factory.mktemp("espelho")
    subprocess.run([sys.executable, str(RAIZ / "tests" / "fixtures" / "gerar_sintetico.py"), str(destino)], check=True)
    return destino


@pytest.fixture(scope="session")
def env_teste(espelho, tmp_path_factory) -> dict:
    env = dict(os.environ)
    env.update({"DTP_FONTE_LOCAL": str(espelho / "ftp"), "DTP_IBGE_LOCAL": str(espelho / "ibge"),
                "DTP_AMBIENTE": "teste-sintetico", "DTP_CACHE": str(tmp_path_factory.mktemp("cache")),
                "DTP_LOG": "WARNING"})
    env.pop("GITHUB_OUTPUT", None)
    return env


def copiar_repo(destino: Path) -> Path:
    repo = destino / "repo"
    shutil.copytree(RAIZ, repo, ignore=IGNORAR)
    # Os testes partem SEMPRE de um repositório sem dados: nunca reutilizam os
    # dados reais versionados em data/ e public/data/.
    shutil.rmtree(repo / "data", ignore_errors=True)
    shutil.rmtree(repo / "public" / "data", ignore_errors=True)
    (repo / "node_modules").symlink_to(RAIZ / "node_modules", target_is_directory=True)
    return repo


@pytest.fixture(scope="session")
def repo_teste(tmp_path_factory, env_teste) -> Path:
    """Cópia do repositório com o histórico sintético completo já promovido."""
    repo = copiar_repo(tmp_path_factory.mktemp("repo"))
    rodar(repo, "atualizar", "--max", "30", env=env_teste)
    rodar(repo, "promover", env=env_teste)
    return repo


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def site_teste(repo_teste, tmp_path_factory):
    """Compila o site com os dados sintéticos e o serve no subcaminho do GitHub Pages."""
    dist = tmp_path_factory.mktemp("dist")
    env = dict(os.environ, DTP_PUBLIC_DIR=str(repo_teste / "public"), BASE_PATH="/dinamicas-do-trabalho-piauiense")
    npx = "npx.cmd" if os.name == "nt" else "npx"
    subprocess.run([npx, "astro", "build", "--outDir", str(dist)], cwd=RAIZ, env=env, check=True, capture_output=True)
    porta = porta_livre()
    proc = subprocess.Popen([sys.executable, str(RAIZ / "scripts" / "servir_subcaminho.py"), str(dist), str(porta)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)
    yield f"http://127.0.0.1:{porta}/dinamicas-do-trabalho-piauiense/"
    proc.terminate()
