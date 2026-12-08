"""Utilidades comuns do pipeline: configuração, caminhos, rede com tentativas,
escrita determinística de arquivos e registro de eventos."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import time
import tomllib
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

RAIZ = Path(__file__).resolve().parent.parent
LOG = logging.getLogger("dtp")

T = TypeVar("T")


class FalhaPipeline(RuntimeError):
    """Erro que impede a publicação do lote."""


def configurar_log(nivel: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, nivel.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def carregar_config() -> dict[str, Any]:
    with open(RAIZ / "config" / "fontes.toml", "rb") as f:
        cfg = tomllib.load(f)
    # Sobrescritas explícitas, usadas apenas em testes automatizados.
    if os.environ.get("DTP_MUNICIPIOS_ESPERADOS"):
        cfg["projeto"]["municipios_esperados"] = int(os.environ["DTP_MUNICIPIOS_ESPERADOS"])
    return cfg


@dataclass(frozen=True)
class Caminhos:
    """Caminhos de trabalho. `raiz` pode ser a raiz do repositório ou uma área
    de preparação (staging), o que permite validar antes de promover."""

    raiz: Path

    @property
    def data(self) -> Path:
        return self.raiz / "data"

    @property
    def ref(self) -> Path:
        return self.data / "ref"

    @property
    def geo(self) -> Path:
        return self.data / "geo"

    @property
    def warehouse(self) -> Path:
        return self.data / "warehouse"

    @property
    def publico(self) -> Path:
        return self.raiz / "public" / "data"

    @property
    def cache(self) -> Path:
        return Path(os.environ.get("DTP_CACHE", RAIZ / ".cache"))

    def garantir(self) -> None:
        for p in (self.ref, self.geo, self.warehouse, self.publico, self.cache):
            p.mkdir(parents=True, exist_ok=True)


def agora_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def normalizar_nome(texto: str) -> str:
    """Remove acentos, espaços e caixa: 'competênciamov' -> 'competenciamov'."""
    t = unicodedata.normalize("NFKD", texto.strip().lstrip("﻿"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return "".join(c for c in t.lower() if c.isalnum())


def escrever_json(caminho: Path, obj: Any, compacto: bool = True) -> None:
    """Escrita determinística (chaves ordenadas) e atômica."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        if compacto:
            json.dump(obj, f, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        else:
            json.dump(obj, f, ensure_ascii=False, sort_keys=True, indent=2)
        f.write("\n")
    os.replace(tmp, caminho)


def ler_json(caminho: Path, padrao: Any = None) -> Any:
    if not caminho.exists():
        return padrao
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def com_tentativas(func: Callable[[], T], descricao: str, cfg: dict[str, Any]) -> T:
    """Executa `func` com tentativas limitadas e espera progressiva."""
    rede = cfg["rede"]
    espera = float(rede["espera_inicial_segundos"])
    ultimo: Exception | None = None
    for tentativa in range(1, int(rede["tentativas"]) + 1):
        try:
            return func()
        except Exception as exc:  # noqa: BLE001 - registramos e repetimos
            ultimo = exc
            LOG.warning("%s: tentativa %d falhou (%s)", descricao, tentativa, type(exc).__name__)
            if tentativa < int(rede["tentativas"]):
                time.sleep(espera)
                espera *= float(rede["fator_espera"])
    raise FalhaPipeline(f"{descricao}: todas as tentativas falharam ({ultimo})")


def baixar_http(url: str, destino: Path, cfg: dict[str, Any]) -> Path:
    """Baixa um recurso HTTP(S) público com tentativas e escrita atômica."""

    def _baixar() -> Path:
        req = urllib.request.Request(url, headers={"User-Agent": cfg["rede"]["user_agent"]})
        with urllib.request.urlopen(req, timeout=cfg["rede"]["timeout_segundos"]) as resp:
            if resp.status != 200:
                raise urllib.error.HTTPError(url, resp.status, "status inesperado", resp.headers, None)
            destino.parent.mkdir(parents=True, exist_ok=True)
            tmp = destino.with_suffix(destino.suffix + ".part")
            with open(tmp, "wb") as f:
                shutil.copyfileobj(resp, f)
        os.replace(tmp, destino)
        return destino

    return com_tentativas(_baixar, f"download {url}", cfg)


def competencia_valida(c: str) -> bool:
    return len(c) == 6 and c.isdigit() and 1 <= int(c[4:]) <= 12 and int(c[:4]) >= 2020


def deslocar_competencia(c: str, meses: int) -> str:
    ano, mes = int(c[:4]), int(c[4:])
    total = ano * 12 + (mes - 1) + meses
    return f"{total // 12:04d}{total % 12 + 1:02d}"


def sequencia_competencias(inicio: str, fim: str) -> list[str]:
    out = []
    c = inicio
    while c <= fim:
        out.append(c)
        c = deslocar_competencia(c, 1)
    return out
