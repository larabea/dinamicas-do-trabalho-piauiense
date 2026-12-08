"""Orquestrador do pipeline.

Uso:
  python -m pipeline.run atualizar [--max N] [--forcar]   # coleta → valida → prepara (staging)
  python -m pipeline.run promover                         # copia o lote validado para o repositório
  python -m pipeline.run publicar                         # regenera public/data a partir de data/ (sem rede)
  python -m pipeline.run validar                          # valida public/data
  python -m pipeline.run territorios                      # valida a composição dos TDs

`atualizar` trabalha numa área de preparação (build/staging). Nada no
repositório é alterado até `promover`, que só é executado depois que o lote
e o build passaram. Se algo falhar, a última versão pública válida é preservada.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from . import caged_fonte, caged_ingest, codigos, geo, publicar, validar
from .common import (LOG, RAIZ, Caminhos, FalhaPipeline, agora_iso, carregar_config, configurar_log,
                     escrever_json, ler_json, sha256_arquivo)

STAGING = RAIZ / "build" / "staging"
RESULTADO = RAIZ / "build" / "resultado.json"


def _preparar_staging() -> Caminhos:
    if STAGING.exists():
        shutil.rmtree(STAGING)
    (STAGING / "public").mkdir(parents=True)
    if (RAIZ / "data").exists():
        shutil.copytree(RAIZ / "data", STAGING / "data")
    if (RAIZ / "public" / "data").exists():
        shutil.copytree(RAIZ / "public" / "data", STAGING / "public" / "data")
    cam = Caminhos(STAGING)
    cam.garantir()
    return cam


def _sair(status: str, detalhe: dict[str, Any], codigo: int) -> None:
    escrever_json(RESULTADO, {"status": status, "em": agora_iso(), **detalhe}, compacto=False)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"status={status}\n")
    LOG.info("Resultado: %s", status)
    sys.exit(codigo)


def cmd_atualizar(args: argparse.Namespace) -> None:
    cfg = carregar_config()
    cam = _preparar_staging()
    indice_path = cam.warehouse / "_indice.json"
    indice: dict[str, Any] = ler_json(indice_path, {})
    manifesto_ant = ler_json(cam.publico / "meta" / "manifest.json", {})
    eventos: dict[str, Any] = {"geografia": None, "caged": [], "codigos": None}
    mudou = False

    # 1) Geografia e municípios (IBGE) — falha não destrói a versão anterior
    metas = {p: ler_json(p) for p in (cam.ref / "municipios_pi.meta.json", cam.geo / "municipios_pi.meta.json")}
    try:
        municipios = geo.obter_municipios(cfg, cam)
        geo.obter_malha(cfg, cam, municipios)
        if all(ant and ant.get("sha256_bruto") == (ler_json(p) or {}).get("sha256_bruto") for p, ant in metas.items()):
            # Fonte inalterada: mantém os metadados anteriores (resultado determinístico).
            for p, ant in metas.items():
                escrever_json(p, ant, compacto=False)
            eventos["geografia"] = {"status": "verificado_sem_mudanca", "em": agora_iso()}
        else:
            eventos["geografia"] = {"status": "coletado", "em": agora_iso()}
            mudou = True
    except Exception as exc:  # noqa: BLE001
        LOG.error("Coleta IBGE falhou: %s", exc)
        municipios = geo.carregar_municipios(cam)
        eventos["geografia"] = {"status": "falha_coleta", "erro": str(exc)[:300]}
        if not municipios:
            LOG.error("Sem lista de municípios anterior: módulo Caged não pode ser processado.")

    # 2) Novo Caged
    fonte = caged_fonte.FonteCaged(cfg, cam)
    try:
        if municipios:
            hoje = agora_iso()[:7].replace("-", "")
            ano_ini = int(hoje[:4]) - 1 - (int(cfg["projeto"]["janela_inicial_competencias"]) // 12)
            desde = max(cfg["projeto"]["primeira_competencia_novo_caged"], f"{ano_ini}01")
            remotos = fonte.listar_arquivos(desde)
            comps_mov = sorted(c for c, tipos in remotos.items() if "MOV" in tipos)
            if not comps_mov:
                raise FalhaPipeline("Nenhum arquivo CAGEDMOV encontrado na fonte")
            alvo = comps_mov[-int(cfg["projeto"]["janela_inicial_competencias"]):]
            pendentes = []
            for c in sorted(alvo, reverse=True):
                for tipo, arq in sorted(remotos[c].items()):
                    reg = indice.get(arq.nome)
                    if args.forcar or not reg or reg.get("assinatura") != arq.assinatura:
                        pendentes.append(arq)
            comps_pend = sorted({a.competencia for a in pendentes}, reverse=True)[: args.max or cfg["projeto"]["max_competencias_por_execucao"]]
            pendentes = [a for a in pendentes if a.competencia in comps_pend]
            LOG.info("Competências na fonte: %s…%s; pendentes nesta execução: %s",
                     comps_mov[0], comps_mov[-1], comps_pend or "nenhuma")

            if pendentes or not (cam.ref / "cnae_secoes.csv").exists():
                lei = fonte.localizar_leiaute()
                lei_path = fonte.baixar(lei) if lei else None
                eventos["codigos"] = codigos.atualizar_tabelas(cfg, cam, lei_path, lei.caminho if lei else "")

            mun6 = {m["codigo_6"] for m in municipios}
            for arq in pendentes:
                caminho = fonte.baixar(arq)
                resumo = caged_ingest.agregar_arquivo(caminho, arq.tipo, arq.competencia, cfg, cam, mun6)
                indice[arq.nome] = {"tipo": arq.tipo, "competencia_divulgacao": arq.competencia,
                                    "assinatura": arq.assinatura, "sha256": sha256_arquivo(caminho),
                                    "origem": arq.caminho, "coletado_em": agora_iso(), **resumo}
                eventos["caged"].append(arq.nome)
                mudou = True
                if not os.environ.get("DTP_MANTER_CACHE"):
                    caminho.unlink(missing_ok=True)
            escrever_json(indice_path, dict(sorted(indice.items())), compacto=False)
    except Exception as exc:  # noqa: BLE001
        fonte.fechar()
        LOG.error("Atualização do Novo Caged falhou: %s", exc)
        _sair("falha", {"etapa": "caged", "erro": str(exc)[:500]}, 1)
    fonte.fechar()

    if not mudou and not args.forcar:
        _sair("sem_novidades", {"mensagem": "A fonte não publicou dados novos; competência mantida."}, 0)

    # 3) Publicação, validação e manifesto (ainda em staging)
    try:
        info = publicar.publicar(cfg, cam)
        rel = validar.validar(cfg, cam)
        escrever_manifesto(cfg, cam, info, rel, indice, eventos, manifesto_ant)
        if not rel.aprovado:
            raise FalhaPipeline("validação reprovada: " + "; ".join(
                f"{i['verificacao']}: {i['detalhe']}" for i in rel.itens if i["resultado"] == "reprovado"))
    except Exception as exc:  # noqa: BLE001
        LOG.error("%s", exc)
        _sair("falha", {"etapa": "publicacao", "erro": str(exc)[:500]}, 1)
    _sair("atualizado", {"arquivos_processados": eventos["caged"],
                         "geografia": eventos["geografia"]}, 0)


def escrever_manifesto(cfg, cam: Caminhos, info, rel, indice, eventos, anterior) -> None:
    geo_meta = ler_json(cam.geo / "municipios_pi.meta.json")
    mun_meta = ler_json(cam.ref / "municipios_pi.meta.json")
    terr = ler_json(cam.publico / "ref" / "territorios.json", {})
    cod_meta = ler_json(cam.ref / "tabelas_codigos.meta.json", {})
    ambiente = os.environ.get("DTP_AMBIENTE", "producao")
    caged = info.get("caged") if info else None
    houve_coleta = bool(eventos and (eventos.get("caged") or (eventos.get("geografia") or {}).get("status") == "coletado"))
    ultima = agora_iso() if houve_coleta else (anterior or {}).get("ultima_coleta_bem_sucedida")
    arquivos = [{"arquivo": k, **{c: v[c] for c in ("tipo", "competencia_divulgacao", "assinatura", "sha256",
                                                     "coletado_em", "registros_uf", "linhas_agregadas",
                                                     "registros_competencia_incoerente", "origem") if c in v}}
                for k, v in sorted(indice.items())]
    m = {
        "projeto": "Dinâmicas do Trabalho Piauiense",
        "autoria": "Projeto independente de Lara Beatriz de Carvalho Silva",
        "ambiente": ambiente,
        "gerado_em": agora_iso(),
        "ultima_coleta_bem_sucedida": ultima,
        "modulos": {
            "geografia": ({"status": "disponivel", **geo_meta, "municipios": mun_meta}
                          if geo_meta else {"status": "indisponivel",
                                            "motivo": "A lista de municípios e a malha do IBGE ainda não foram coletadas. Execute o workflow “Atualizar dados”."}),
            "caged": ({"status": "disponivel", "fonte": "Novo Caged — microdados PDET/MTE",
                       "metodo": cfg["caged"]["metodo"], "competencia_mais_recente": caged["comps"][-1],
                       "competencia_inicial": caged["comps"][0], "competencias": len(caged["comps"]),
                       "ajustes_declarados_ate": caged["ajustes_declarados_ate"], "arquivos": arquivos}
                      if caged else {"status": "indisponivel",
                                     "motivo": "Os microdados do Novo Caged ainda não foram coletados. O FTP do PDET não é acessível a partir do ambiente em que o projeto foi construído; a coleta ocorre no GitHub Actions (workflow “Atualizar dados”)."}),
            "territorios": {"status": "disponivel" if terr.get("habilitado") else "desabilitado",
                            "justificativa": terr.get("justificativa", ""),
                            "referencia_legal": terr.get("referencia_legal", "")},
            "codigos": cod_meta or {"status": "indisponivel"},
        },
        "parametros": {"base_minima_taxa_mapa": cfg["mapa"]["base_minima_taxa_mapa"], **cfg["ocupacoes"],
                       "janela_inicial_competencias": cfg["projeto"]["janela_inicial_competencias"]},
        "validacao": {"resultado": "aprovado" if rel.aprovado else "reprovado", "verificacoes": rel.itens},
        "reconciliacao": rel.reconciliacao,
    }
    escrever_json(cam.publico / "meta" / "manifest.json", m, compacto=False)


def cmd_promover(_: argparse.Namespace) -> None:
    res = ler_json(RESULTADO, {})
    if res.get("status") != "atualizado":
        LOG.error("Nada a promover (status: %s)", res.get("status"))
        sys.exit(1)
    for rel in ("data", "public/data"):
        destino = RAIZ / rel
        tmp = destino.with_name(destino.name + ".novo")
        if tmp.exists():
            shutil.rmtree(tmp)
        shutil.copytree(STAGING / rel, tmp)
        if destino.exists():
            shutil.rmtree(destino)
        tmp.rename(destino)
    LOG.info("Lote promovido para data/ e public/data/")


def cmd_publicar(_: argparse.Namespace) -> None:
    cfg = carregar_config()
    cam = Caminhos(RAIZ)
    cam.garantir()
    info = publicar.publicar(cfg, cam)
    rel = validar.validar(cfg, cam)
    escrever_manifesto(cfg, cam, info, rel, ler_json(cam.warehouse / "_indice.json", {}), None,
                       ler_json(cam.publico / "meta" / "manifest.json", {}))
    print(json.dumps({"aprovado": rel.aprovado}, ensure_ascii=False))
    sys.exit(0 if rel.aprovado else 1)


def cmd_validar(_: argparse.Namespace) -> None:
    cfg = carregar_config()
    rel = validar.validar(cfg, Caminhos(RAIZ))
    for i in rel.itens:
        print(f"[{i['resultado']:>9}] {i['verificacao']}: {i['detalhe']}")
    sys.exit(0 if rel.aprovado else 1)


def cmd_territorios(_: argparse.Namespace) -> None:
    cfg = carregar_config()
    muns = geo.carregar_municipios(Caminhos(RAIZ))
    t = geo.carregar_territorios(cfg, muns)
    print("habilitado" if t["habilitado"] else f"desabilitado: {t['justificativa']}")


def main() -> None:
    configurar_log(os.environ.get("DTP_LOG", "INFO"))
    p = argparse.ArgumentParser(prog="pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("atualizar")
    a.add_argument("--max", type=int, default=0, help="máximo de competências nesta execução")
    a.add_argument("--forcar", action="store_true", help="reprocessa mesmo sem mudança na fonte")
    sub.add_parser("promover")
    sub.add_parser("publicar")
    sub.add_parser("validar")
    sub.add_parser("territorios")
    args = p.parse_args()
    {"atualizar": cmd_atualizar, "promover": cmd_promover, "publicar": cmd_publicar,
     "validar": cmd_validar, "territorios": cmd_territorios}[args.cmd](args)


if __name__ == "__main__":
    main()
