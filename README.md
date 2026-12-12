<div align="center">

# Dinâmicas do Trabalho Piauiense

**Monitor mensal do emprego com carteira assinada no Piauí: admissões, desligamentos e saldo por município, atividade e ocupação**

[![Painel](https://img.shields.io/badge/painel-larabea.github.io-2f6f8f?style=flat-square)](https://larabea.github.io/dinamicas-do-trabalho-piauiense/)
[![Dados](https://img.shields.io/badge/dados-Novo%20Caged%20%C2%B7%20IBGE-5a7d4f?style=flat-square)](https://larabea.github.io/dinamicas-do-trabalho-piauiense/dados-e-fontes/)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-6b6b6b?style=flat-square)](LICENSE)

### [Acessar o painel →](https://larabea.github.io/dinamicas-do-trabalho-piauiense/)

</div>

## Sobre

O **Dinâmicas do Trabalho Piauiense** mostra, mês a mês, como o emprego formal se movimenta no Piauí: onde se contrata, onde se demite e quais atividades e ocupações puxam o saldo em cada um dos **224 municípios** do estado.

Os números vêm exclusivamente dos microdados oficiais do **Novo Caged** (PDET/Ministério do Trabalho e Emprego) e da geografia oficial do **IBGE**. O painel se atualiza sozinho quando o Ministério publica uma nova competência.

É uma leitura clara e reprodutível do mercado de trabalho formal piauiense, pensada para pesquisa, jornalismo de dados, gestão pública e sociedade civil.

Projeto independente de **Lara Beatriz de Carvalho Silva**. Não é publicação oficial do MTE, do IBGE nem do Governo do Estado do Piauí.

## O que o painel oferece

**Páginas:** Painel · Ocupações em expansão · Metodologia · Dados e fontes.

- **Mapa interativo dos 224 municípios** com saldo, admissões, desligamentos ou variação das admissões em 12 meses, acompanhado de tabela alternativa e busca por município.
- **Filtros** de período (um mês ou janela de 12 meses), abrangência (Piauí ou município) e atividade (seção CNAE). Os filtros ficam no endereço da página: o botão **Copiar link** compartilha exatamente a visão escolhida.
- **Comparação de até 3 municípios**, inclusive com o mesmo período do ano anterior.
- **Séries mensais** de admissões e desligamentos, saldo mensal, saldo acumulado em 12 meses e decomposição da variação por atividade.
- **Rankings** de atividades (divisões CNAE) e de ocupações (CBO 2002).
- **Ocupações em expansão:** ocupações que mais aumentaram as admissões nos últimos 12 meses em relação aos 12 anteriores, com limites mínimos de volume para evitar ruído.
- **Ficha para impressão** do recorte selecionado.
- **Download em CSV** dos dados de cada bloco.
- Funciona no computador e no celular, com navegação por teclado.

## Cobertura dos dados

| Componente | Fonte | Situação | Cobertura |
|---|---|---|---|
| Movimentações do emprego formal | Novo Caged (PDET/MTE) | Em produção | novembro de 2024 a outubro de 2026 (24 competências), com verificação diária de novas publicações |
| Municípios e malha territorial | IBGE: APIs de Localidades e de Malhas | Em produção | 224 municípios; malha municipal de 2022 |
| Classificações de atividade e ocupação | CNAE 2.0 (IBGE) e CBO 2002 (MTE) | Em produção | tabelas compatíveis com o leiaute do Novo Caged |
| Territórios de Desenvolvimento | Governo do Estado do Piauí | **Desativado** | a composição municipal não pôde ser verificada na fonte oficial; o recorte por município continua disponível |
| Controle de qualidade | Validação automatizada | Aprovado, com um aviso | esquema, chaves, cobertura, unidades, duplicidades e totalizações aprovados; a conciliação com totais oficiais fica em aviso porque ainda não há valores oficiais registrados para comparação |

Datas de coleta, arquivos processados e o resultado de cada verificação estão na página [Dados e fontes](https://larabea.github.io/dinamicas-do-trabalho-piauiense/dados-e-fontes/).

## Como ler os números

- **Série com ajustes.** O painel soma, para cada mês, as movimentações declaradas no prazo, as declarações fora do prazo que se referem àquele mês e subtrai as exclusões. Por isso os números recentes podem mudar em publicações seguintes.
- **Saldo** é admissões menos desligamentos no período. Não é estoque de empregos nem taxa de desemprego: saldo positivo não significa que o desemprego caiu.
- **Município** é o local do estabelecimento empregador, não onde o trabalhador mora.
- **Cobertura:** apenas emprego com carteira assinada (CLT). Servidores estatutários e trabalho informal ficam fora.
- **Municípios pequenos** podem oscilar muito com a contratação ou a demissão de poucas empresas.

Detalhes, fórmulas e limites mínimos em [Metodologia](https://larabea.github.io/dinamicas-do-trabalho-piauiense/metodologia/).

## Atualização automática

O painel se mantém atualizado por GitHub Actions, **sem servidor próprio, banco de dados, login, serviços pagos ou credenciais**:

1. Todo dia, às 10h17 (horário de Brasília), o workflow **Atualizar dados** verifica se o PDET publicou uma nova competência. Sem novidade, encerra sem alterar nada.
2. Quando há dados novos, ele coleta, valida, roda os testes e compila o site. Só então salva os dados e publica.
3. Se qualquer etapa falhar, a última versão pública válida continua no ar.
4. O workflow **Publicar site** roda a cada envio para a branch `main`: testes, validação, build e publicação.

Para forçar uma atualização: *Actions → Atualizar dados → Run workflow*.

## Tecnologia

| Camada | Ferramentas |
|---|---|
| Site estático | [Astro](https://astro.build/) + TypeScript |
| Mapas | [MapLibre GL JS](https://maplibre.org/) com polígonos locais do IBGE, sem token nem provedor comercial |
| Gráficos | [Apache ECharts](https://echarts.apache.org/) |
| Dados | Python + [DuckDB](https://duckdb.org/) para ingestão, validação e agregação; [mapshaper](https://mapshaper.org/) para a malha |
| Entrega | o navegador carrega apenas arquivos JSON agregados, divididos por tema e período |
| Automação e hospedagem | GitHub Actions + GitHub Pages |

## Qualidade e testes

A suíte de testes automatizados roda a cada publicação. Ela gera um espelho sintético das fontes e executa o pipeline em uma cópia temporária isolada, cobrindo:

- **Pipeline:** carga, idempotência, revisão de arquivos, ausência de novidades, falha simulada e fonte fora do ar.
- **Interface**, no subcaminho `/dinamicas-do-trabalho-piauiense/`: mapa, filtros, comparação, estados sem dados, CSV, impressão, navegação por teclado e celular.

Os dados sintéticos existem apenas dentro dos testes e nunca são publicados. Detalhes em [docs/testes.md](docs/testes.md).

## Como rodar localmente

Requisitos: [Node.js 22](https://nodejs.org/), [Python 3.13](https://www.python.org/downloads/) (no Windows, marque *Add python.exe to PATH*), [Git](https://git-scm.com/) e um editor como o VS Code.

```powershell
git clone https://github.com/larabea/dinamicas-do-trabalho-piauiense.git
cd dinamicas-do-trabalho-piauiense
npm ci
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
npm run dev
```

Abra `http://localhost:4321/dinamicas-do-trabalho-piauiense/`.

Para conferir a versão de produção no mesmo subcaminho do GitHub Pages:

```powershell
npm run build
python scripts/servir_subcaminho.py dist 4321
```

**Dicas para Windows:** se o PowerShell bloquear a ativação do ambiente, rode uma vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. Mantenha o projeto fora do OneDrive (por exemplo, em `C:\Users\SEU_USUARIO\GitHub`) para evitar lentidão na sincronização. No Linux ou macOS, use `python3` no lugar de `py` e `source .venv/bin/activate`.

<details>
<summary>Atualizar os dados manualmente</summary>

```powershell
python -m pipeline.run atualizar   # coleta e valida numa área de preparação
python -m pipeline.run promover    # publica o lote, se a validação foi aprovada
python -m pipeline.run validar     # relatório de validação de public/data
npm run build
```

Opções: `--max 12` (número de competências na execução) e `--forcar` (reprocessa mesmo sem mudança na fonte).

A coleta usa o FTP do PDET (porta 21, modo passivo). Se a sua rede não permitir esse acesso, use o workflow do GitHub. Arquivos `.7z` são extraídos com `7z` ou, na falta dele, com `py7zr`.

</details>

<details>
<summary>Rodar os testes</summary>

```powershell
python -m playwright install chromium
python -m pytest
```

</details>

<details>
<summary>Estrutura do repositório</summary>

```
config/          fontes.toml (endpoints, parâmetros, limites), territórios, reconciliação
pipeline/        coleta (FTP/IBGE), ingestão DuckDB, publicação, validação, orquestrador
data/            armazém versionado: Parquet agregados do Piauí, tabelas de referência, malha
public/data/     arquivos JSON publicados no site (gerados pelo pipeline)
src/             site Astro: páginas, painel, mapa, gráficos, ficha e estilos
tests/           espelho sintético, testes do pipeline e testes de interface (Playwright)
docs/            fontes, metodologia, dicionário de dados e testes
scripts/         servidor local no subcaminho do GitHub Pages
.github/         workflows de publicação e de atualização de dados
```

</details>

<details>
<summary>Reutilizar o projeto em outra conta</summary>

1. Crie um repositório público chamado `dinamicas-do-trabalho-piauiense` e envie os arquivos.
2. Em *Settings → Pages*, escolha *Source: GitHub Actions*.
3. Em *Settings → Actions → General → Workflow permissions*, marque *Read and write permissions*.
4. Em *Actions → Atualizar dados → Run workflow*, informe 24 em *Máximo de competências* para coletar a janela completa (cerca de 35 minutos).
5. O site fica disponível em `https://SEU_USUARIO.github.io/dinamicas-do-trabalho-piauiense/`.

</details>

## Documentação

[Fontes](docs/fontes.md) · [Metodologia](docs/metodologia.md) · [Dicionário de dados](docs/dicionario-de-dados.md) · [Testes](docs/testes.md) · [Licenças e atribuições](ATRIBUICOES.md)

## Como citar

SILVA, Lara Beatriz de Carvalho. **Dinâmicas do Trabalho Piauiense**: monitor mensal do emprego formal no Piauí. [*S. l.*]: [*s. n.*], 2026. Painel de dados. Disponível em: https://larabea.github.io/dinamicas-do-trabalho-piauiense/. Acesso em: 12 dez. 2026. Dados: Novo Caged (PDET/MTE) e IBGE.

Para citar um número do painel: *Fonte: Novo Caged/MTE. Elaboração: Dinâmicas do Trabalho Piauiense.*

## Licença

Código sob licença [MIT](LICENSE). Dados: Novo Caged/MTE e IBGE; bibliotecas de terceiros sob suas próprias licenças (Astro, MapLibre GL JS, Apache ECharts, DuckDB, mapshaper). Ver [ATRIBUICOES.md](ATRIBUICOES.md).
