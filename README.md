# Dinâmicas do Trabalho Piauiense

**Monitor mensal do emprego formal no Piauí: admissões, desligamentos e saldo por território, setor e ocupação.**

🔗 **Acesse o painel: [larabea.github.io/dinamicas-do-trabalho-piauiense](https://larabea.github.io/dinamicas-do-trabalho-piauiense/)**
· [Ver outubro de 2026](https://larabea.github.io/dinamicas-do-trabalho-piauiense/?p=202610)

---

## Sobre o projeto

*Dinâmicas do Trabalho Piauiense* acompanha, mês a mês, como o emprego com carteira assinada se movimenta
no Piauí: **onde se contrata, onde se demite e quais setores e ocupações puxam o saldo** em cada um dos
224 municípios. O painel usa os microdados oficiais do **Novo Caged** (PDET/Ministério do Trabalho e
Emprego) e a geografia oficial do **IBGE**.

O objetivo é oferecer uma leitura clara, atualizada e reprodutível do mercado de trabalho formal
piauiense, útil para pesquisa, jornalismo de dados, gestão pública e sociedade civil.

Projeto independente de **Lara Beatriz de Carvalho Silva**. Não é publicação oficial do MTE, do IBGE ou
do Governo do Estado do Piauí.

## Cobertura dos dados

*Posição em 9 de dezembro de 2026.*

| Componente | Fonte | Situação | Cobertura |
|---|---|---|---|
| Movimentações do emprego formal | Novo Caged — PDET/MTE | Em produção | Novembro de 2024 a outubro de 2026 (24 competências), com verificação diária de novas publicações |
| Municípios e malha territorial | IBGE — APIs de Localidades e de Malhas | Em produção | 224 municípios; malha municipal de 2022 |
| Classificações de atividade e ocupação | CNAE 2.0 (IBGE) e CBO 2002 (MTE) | Em produção | Tabelas compatíveis com o leiaute do Novo Caged |
| Controle de qualidade | Validação automatizada | Aprovado | Esquema, chaves, cobertura, unidades, duplicidades e totalizações |

Datas de coleta, arquivos processados e o resultado de cada verificação ficam na página
[Dados e fontes](https://larabea.github.io/dinamicas-do-trabalho-piauiense/dados-e-fontes/).
Todos os números publicados vêm exclusivamente dos arquivos oficiais.

## Atualização automática

O painel se mantém atualizado por **GitHub Actions**, sem servidor próprio, banco de dados, login,
serviços pagos ou credenciais:

1. **Todo dia, às 10h17 (horário de Brasília)**, o workflow **Atualizar dados** verifica se o PDET publicou
   uma nova competência. Sem novidade, encerra sem alterar nada.
2. Quando há dados novos, **coleta, valida, roda os testes e compila o site**, e só então salva os dados e publica.
3. Se qualquer etapa falhar, a **última versão pública válida continua no ar**.
4. O workflow **Publicar site** roda a cada envio para a branch `main`: testes → validação → build → publicação.

Para forçar uma atualização: **Actions → Atualizar dados → Run workflow**.

## Tecnologia

| Camada | Ferramentas |
|---|---|
| Site estático | [Astro](https://astro.build/) + TypeScript |
| Mapas | [MapLibre GL JS](https://maplibre.org/) com polígonos locais do IBGE, sem token ou provedor comercial |
| Gráficos | [Apache ECharts](https://echarts.apache.org/) |
| Dados | Python + [DuckDB](https://duckdb.org/) para ingestão, validação e agregação |
| Entrega | O navegador carrega apenas arquivos JSON agregados, divididos por tema e período |
| Automação e hospedagem | GitHub Actions + GitHub Pages |

## Qualidade e testes

O projeto tem uma suíte de testes automatizados que roda a cada publicação. Ela gera um espelho
**sintético** das fontes e executa o pipeline numa cópia temporária isolada, cobrindo:

- carga, idempotência, revisão de arquivos, ausência de novidades, falha simulada e fonte fora do ar;
- compilação do site e testes de interface no subcaminho `/dinamicas-do-trabalho-piauiense/`: mapa,
  filtros, comparação, estados sem dados, CSV, impressão, navegação por teclado e celular.

Os dados sintéticos existem apenas dentro dos testes e nunca são publicados. Detalhes em
[`docs/testes.md`](docs/testes.md).

## Como rodar localmente

**Requisitos:** [Node.js 22](https://nodejs.org/), [Python 3.13](https://www.python.org/downloads/)
(no Windows, marque “Add python.exe to PATH”), [Git](https://git-scm.com/) e um editor como o VS Code.

```powershell
git clone https://github.com/larabea/dinamicas-do-trabalho-piauiense.git
cd dinamicas-do-trabalho-piauiense
npm ci
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
npm run dev
```

Abra <http://localhost:4321/dinamicas-do-trabalho-piauiense/>.

Para conferir a versão de produção no mesmo subcaminho do GitHub Pages:

```powershell
npm run build
python scripts/servir_subcaminho.py dist 4321
```

> **Dicas para Windows:** se o PowerShell bloquear a ativação do ambiente, rode uma vez
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. Mantenha o projeto fora do OneDrive
> (por exemplo, em `C:\Users\SEU_USUARIO\GitHub`) para evitar lentidão na sincronização.

### Atualizar os dados manualmente

```powershell
python -m pipeline.run atualizar     # coleta e valida numa área de preparação
python -m pipeline.run promover      # publica o lote, se a validação foi aprovada
python -m pipeline.run validar       # relatório de validação de public/data
npm run build
```

Opções: `--max 12` (número de competências na execução) e `--forcar` (reprocessa mesmo sem mudança na
fonte). A coleta usa o FTP do PDET (porta 21, modo passivo); se a sua rede não permitir esse acesso,
use o workflow do GitHub. Arquivos `.7z` são extraídos com `7z` ou, na falta dele, com `py7zr`.

### Testes

```powershell
python -m playwright install chromium
python -m pytest
```

## Estrutura do repositório

```
config/          fontes.toml (endpoints, parâmetros, limites), territórios, reconciliação
pipeline/        coleta (FTP/IBGE), ingestão DuckDB, publicação, validação, orquestrador
data/            armazém versionado: Parquet agregados do PI, tabelas de referência, malha
public/data/     arquivos JSON publicados no site (gerados pelo pipeline)
src/             site Astro: páginas, painel, mapa, gráficos, ficha e estilos
tests/           espelho sintético, testes do pipeline e testes de interface (Playwright)
docs/            fontes, metodologia, dicionário de dados e testes
scripts/         servidor local no subcaminho do GitHub Pages
.github/         workflows de publicação e de atualização de dados
```

## Reutilizar o projeto em outra conta

1. Crie um repositório **público** chamado `dinamicas-do-trabalho-piauiense` e envie os arquivos.
2. Em **Settings → Pages**, escolha **Source: GitHub Actions**.
3. Em **Settings → Actions → General → Workflow permissions**, marque **Read and write permissions**.
4. Em **Actions → Atualizar dados → Run workflow**, informe `24` em “Máximo de competências” para
   coletar a janela completa (cerca de 35 minutos).
5. O site fica disponível em `https://SEU_USUARIO.github.io/dinamicas-do-trabalho-piauiense/`.

## Documentação

[Fontes](docs/fontes.md) · [Metodologia](docs/metodologia.md) ·
[Dicionário de dados](docs/dicionario-de-dados.md) · [Testes](docs/testes.md) ·
[Licenças e atribuições](ATRIBUICOES.md)

## Como citar

> SILVA, Lara Beatriz de Carvalho. *Dinâmicas do Trabalho Piauiense: monitor mensal do emprego formal no
> Piauí.* 2026. Disponível em: <https://larabea.github.io/dinamicas-do-trabalho-piauiense/>.
> Dados: Novo Caged (PDET/MTE) e IBGE.

## Licença

Código sob licença MIT (arquivo `LICENSE`). Dados: Novo Caged/MTE e IBGE (ver `ATRIBUICOES.md`).
Fonte para citação: “Novo Caged/MTE. Elaboração: Dinâmicas do Trabalho Piauiense”.
