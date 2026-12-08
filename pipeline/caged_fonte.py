"""Acesso aos arquivos oficiais do Novo Caged no FTP do PDET/MTE.

Modo padrão: FTP anônimo, modo passivo, com tentativas e espera progressiva.
Modo local (testes): defina DTP_FONTE_LOCAL com uma pasta que espelhe a
estrutura do FTP ({base}/{AAAA}/{AAAAMM}/CAGEDMOV{AAAAMM}.7z ...).
"""
from __future__ import annotations

import ftplib
import os
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .common import LOG, Caminhos, FalhaPipeline, com_tentativas, normalizar_nome

RE_ARQ = re.compile(r"^CAGED(MOV|FOR|EXC)(\d{6})\.7z$", re.IGNORECASE)


@dataclass(frozen=True)
class ArquivoRemoto:
    tipo: str           # MOV | FOR | EXC
    competencia: str    # competência de divulgação do arquivo (AAAAMM)
    caminho: str        # caminho remoto
    tamanho: int
    modificado: str     # carimbo informado pela fonte (pode ser vazio)

    @property
    def nome(self) -> str:
        return f"CAGED{self.tipo}{self.competencia}.7z"

    @property
    def assinatura(self) -> str:
        """Identifica a versão publicada do arquivo (tamanho + data na fonte)."""
        return f"{self.tamanho}:{self.modificado}"


class FonteCaged:
    def __init__(self, cfg: dict[str, Any], cam: Caminhos):
        self.cfg = cfg
        self.cam = cam
        self.base = cfg["caged"]["ftp_diretorio_base"]
        local = os.environ.get("DTP_FONTE_LOCAL")
        self.local = Path(local) if local else None
        self._ftp: ftplib.FTP | None = None

    # ------------------------------------------------------------------ FTP
    def _conectar(self) -> ftplib.FTP:
        if self._ftp is not None:
            try:
                self._ftp.voidcmd("NOOP")
                return self._ftp
            except Exception:  # noqa: BLE001
                self._ftp = None

        def _c() -> ftplib.FTP:
            ftp = ftplib.FTP(timeout=self.cfg["rede"]["timeout_segundos"], encoding="latin-1")
            ftp.connect(self.cfg["caged"]["ftp_host"], 21)
            ftp.login()  # anônimo
            ftp.set_pasv(True)
            return ftp

        self._ftp = com_tentativas(_c, "conexão FTP PDET", self.cfg)
        return self._ftp

    def fechar(self) -> None:
        if self._ftp is not None:
            try:
                self._ftp.quit()
            except Exception:  # noqa: BLE001
                pass
            self._ftp = None

    def _listar(self, caminho: str) -> list[tuple[str, dict[str, str]]]:
        if self.local:
            p = self.local / caminho.lstrip("/")
            if not p.exists():
                return []
            out = []
            for item in sorted(p.iterdir()):
                st = item.stat()
                out.append((item.name, {"type": "dir" if item.is_dir() else "file",
                                        "size": str(st.st_size),
                                        "modify": time.strftime("%Y%m%d%H%M%S", time.gmtime(st.st_mtime))}))
            return out

        def _l() -> list[tuple[str, dict[str, str]]]:
            ftp = self._conectar()
            try:
                return [(n, f) for n, f in ftp.mlsd(caminho) if n not in (".", "..")]
            except ftplib.error_perm:
                # Servidor sem MLSD: usa NLST + SIZE + MDTM.
                nomes = [n.rsplit("/", 1)[-1] for n in ftp.nlst(caminho)]
                out = []
                for n in nomes:
                    alvo = f"{caminho}/{n}"
                    fatos = {"type": "dir", "size": "0", "modify": ""}
                    try:
                        fatos["size"] = str(ftp.size(alvo) or 0)
                        fatos["type"] = "file"
                        fatos["modify"] = ftp.voidcmd(f"MDTM {alvo}").split()[-1]
                    except ftplib.error_perm:
                        pass
                    out.append((n, fatos))
                return out

        return com_tentativas(_l, f"listagem FTP {caminho}", self.cfg)

    # ------------------------------------------------------------ consultas
    def listar_arquivos(self, desde: str) -> dict[str, dict[str, ArquivoRemoto]]:
        """Arquivos publicados com competência de divulgação >= `desde`."""
        resultado: dict[str, dict[str, ArquivoRemoto]] = {}
        anos = [n for n, f in self._listar(self.base) if f.get("type") == "dir" and n.isdigit()]
        for ano in sorted(anos):
            if int(ano) < int(desde[:4]):
                continue
            for comp, f in self._listar(f"{self.base}/{ano}"):
                if f.get("type") != "dir" or not re.fullmatch(r"\d{6}", comp) or comp < desde:
                    continue
                for nome, ff in self._listar(f"{self.base}/{ano}/{comp}"):
                    m = RE_ARQ.match(nome)
                    if not m or ff.get("type") == "dir":
                        continue
                    tipo, c = m.group(1).upper(), m.group(2)
                    resultado.setdefault(c, {})[tipo] = ArquivoRemoto(
                        tipo=tipo, competencia=c, caminho=f"{self.base}/{ano}/{comp}/{nome}",
                        tamanho=int(ff.get("size") or 0), modificado=ff.get("modify", ""))
        return resultado

    def localizar_leiaute(self) -> ArquivoRemoto | None:
        padroes = self.cfg["caged"]["leiaute_padrao_nome"]
        for nome, f in self._listar(self.base):
            n = normalizar_nome(nome)
            if f.get("type") != "dir" and n.endswith("xlsx") and all(p in n for p in padroes):
                return ArquivoRemoto("LEIAUTE", "", f"{self.base}/{nome}",
                                     int(f.get("size") or 0), f.get("modify", ""))
        return None

    def baixar(self, arq: ArquivoRemoto) -> Path:
        destino = self.cam.cache / "caged" / Path(arq.caminho).name
        destino.parent.mkdir(parents=True, exist_ok=True)
        if destino.exists() and destino.stat().st_size == arq.tamanho and arq.tamanho > 0:
            LOG.info("Cache reutilizado: %s", destino.name)
            return destino
        if self.local:
            shutil.copyfile(self.local / arq.caminho.lstrip("/"), destino)
            return destino

        def _b() -> Path:
            ftp = self._conectar()
            tmp = destino.with_suffix(destino.suffix + ".part")
            with open(tmp, "wb") as f:
                ftp.retrbinary(f"RETR {arq.caminho}", f.write, blocksize=1 << 16)
            if arq.tamanho and tmp.stat().st_size != arq.tamanho:
                raise FalhaPipeline(f"Tamanho divergente em {arq.nome}")
            os.replace(tmp, destino)
            return destino

        LOG.info("Baixando %s (%.1f MB)", arq.caminho, arq.tamanho / 1e6)
        caminho = com_tentativas(_b, f"download {arq.nome}", self.cfg)
        time.sleep(2)  # respeito ao servidor entre downloads sucessivos
        return caminho
