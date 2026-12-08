"""Gera um espelho LOCAL e SINTÉTICO das fontes (FTP do PDET e API do IBGE)
para testes automatizados do pipeline e da interface.

ATENÇÃO: todos os valores aqui são aleatórios (semente fixa) e NÃO representam
o Piauí. Municípios, geometria (uma grade de quadrados), códigos e rótulos são
fictícios. Estes arquivos nunca são publicados: o pipeline marca o manifesto
com ambiente = "teste-sintetico" e a interface exibe uma faixa de aviso.

Uso: python tests/fixtures/gerar_sintetico.py DESTINO
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import openpyxl
import py7zr

CABECALHO = ("competênciamov;região;uf;município;seção;subclasse;saldomovimentação;cbo2002ocupação;"
             "categoria;graudeinstrução;idade;horascontratuais;raçacor;sexo;tipoempregador;"
             "tipoestabelecimento;tipomovimentação;tipodedeficiência;indtrabintermitente;indtrabparcial;"
             "salário;tamestabjan;indicadoraprendiz;origemdainformação;competênciadec;"
             "indicadordeforadoprazo;unidadesaláriocódigo;valorsaláriofixo")

SECOES = {"A": ["01", "02"], "C": ["10", "14", "23"], "F": ["41", "42", "43"], "G": ["45", "46", "47"],
          "H": ["49", "52"], "I": ["55", "56"], "M": ["69", "71"], "N": ["78", "81", "82"],
          "P": ["85"], "Q": ["86", "87"]}
CBOS = {"A": ["622020", "621005"], "C": ["784205", "763210", "715210"], "F": ["717020", "715505", "715615"],
        "G": ["521110", "421125", "414105"], "H": ["782510", "783215"], "I": ["513205", "513435"],
        "M": ["252105", "214205"], "N": ["514320", "517330", "411010"], "P": ["231105", "234604"],
        "Q": ["322205", "223505", "515105"]}
N_MUN = 224
COMPS = []
a, m = 2023, 11
for _ in range(26):
    COMPS.append(f"{a}{m:02d}")
    m += 1
    if m == 13:
        a, m = a + 1, 1


def municipios() -> list[dict]:
    out = []
    for i in range(N_MUN):
        base = f"22{i:04d}"  # 6 dígitos fictícios
        dv = sum(int(c) for c in base) % 10
        out.append({"id": int(base + str(dv)), "nome": f"Município Sintético {i + 1:03d}"})
    return out


def malha(muns: list[dict]) -> dict:
    feats = []
    for i, m in enumerate(muns):
        col, lin = i % 16, i // 16
        x0, y0 = -45.5 + col * 0.35, -3.0 - lin * 0.45
        ring = [[x0, y0], [x0 + 0.35, y0], [x0 + 0.35, y0 - 0.45], [x0, y0 - 0.45], [x0, y0]]
        feats.append({"type": "Feature", "properties": {"codarea": str(m["id"])},
                      "geometry": {"type": "Polygon", "coordinates": [ring]}})
    return {"type": "FeatureCollection", "features": feats}


def linha(comp_mov: str, uf: str, mun6: str, sec: str, div: str, cbo: str, saldo: int, comp_dec: str, fora: int) -> str:
    sub = f"{div}{random.randint(1, 9)}{random.randint(1, 9)}{random.randint(0, 9)}{random.randint(1, 99):02d}"
    tipo = random.choice([10, 20, 35]) if saldo == 1 else random.choice([31, 32, 40])
    sal = f"{random.randint(1412, 6000)},{random.randint(0, 99):02d}"
    return ";".join(map(str, [comp_mov, 2, uf, mun6, sec, int(sub), saldo, cbo, 101, random.randint(1, 11),
                              random.randint(18, 64), 44, random.randint(1, 6), random.choice([1, 3]), 0, 1,
                              tipo, 0, 0, 0, sal, random.randint(1, 10), 0, 1, comp_dec, fora, 5, sal]))


def gerar(dest: Path) -> None:
    random.seed(20240501)
    ibge = dest / "ibge"
    ibge.mkdir(parents=True, exist_ok=True)
    muns = municipios()
    json.dump(muns, open(ibge / "municipios.json", "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(malha(muns), open(ibge / "malha.geojson", "w", encoding="utf-8"))
    divs = [{"id": d, "descricao": f"Divisão sintética {d}", "secao": {"id": s, "descricao": f"Seção sintética {s}"}}
            for s, ds in SECOES.items() for d in ds]
    json.dump(divs, open(ibge / "cnae_divisoes.json", "w", encoding="utf-8"), ensure_ascii=False)

    base = dest / "ftp" / "pdet" / "microdados" / "NOVO CAGED"
    base.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for aba, linhas in (("seção", [(s, f"Seção sintética {s}") for s in SECOES]),
                        ("cbo2002ocupação", [(int(c), f"Ocupação sintética {c}") for cs in CBOS.values() for c in cs])):
        ws = wb.create_sheet(aba)
        ws.append(["Código", "Descrição"])
        for ln in linhas:
            ws.append(list(ln))
    wb.save(base / "Layout Novo Caged Movimentação.xlsx")

    pesos = [max(1, int(400 / (i + 1) ** 0.9)) for i in range(N_MUN)]
    pesos[7] = 0  # um município sem movimentações (testa o estado "zero")
    tardias: dict[str, list[str]] = {}
    mov_ant: list[str] = []
    for k, comp in enumerate(COMPS):
        mov = [CABECALHO]
        for i, m in enumerate(muns):
            mun6 = str(m["id"])[:6]
            for _ in range(pesos[i]):
                sec = random.choice(list(SECOES))
                div = random.choice(SECOES[sec])
                cbo = random.choice(CBOS[sec])
                tendencia = 0.55 + (0.12 * k / 25 if sec in ("F", "Q") else 0) - (0.08 if sec == "G" and k > 18 else 0)
                saldo = 1 if random.random() < tendencia else -1
                mov.append(linha(comp, "22", mun6, sec, div, cbo, saldo, comp, 0))
                if random.random() < 0.02 and k + 1 < len(COMPS):
                    tardias.setdefault(COMPS[k + 1], []).append(linha(comp, "22", mun6, sec, div, cbo, saldo, COMPS[k + 1], 1))
        for _ in range(300):  # registros de outra UF (devem ser filtrados)
            mov.append(linha(comp, "23", "230440", "G", "47", "521110", 1, comp, 0))
        pasta = base / comp[:4] / comp
        pasta.mkdir(parents=True, exist_ok=True)
        escrever_7z(pasta / f"CAGEDMOV{comp}.7z", f"CAGEDMOV{comp}.txt", mov)
        escrever_7z(pasta / f"CAGEDFOR{comp}.7z", f"CAGEDFOR{comp}.txt", [CABECALHO] + tardias.get(comp, []))
        exc = [CABECALHO]
        if k > 0:
            # exclusões: cancelam algumas movimentações de competências anteriores
            for ln in random.sample(mov_ant[1:-300], 5):
                partes = ln.split(";")
                partes[24] = comp
                exc.append(";".join(partes))
        escrever_7z(pasta / f"CAGEDEXC{comp}.7z", f"CAGEDEXC{comp}.txt", exc)
        mov_ant = mov
    print(f"Espelho sintético gerado em {dest} ({len(COMPS)} competências)")


def escrever_7z(destino: Path, nome: str, linhas: list[str]) -> None:
    txt = destino.with_suffix(".txt")
    txt.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    with py7zr.SevenZipFile(destino, "w") as z:
        z.write(txt, arcname=nome)
    txt.unlink()


if __name__ == "__main__":
    gerar(Path(sys.argv[1]))
