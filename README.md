# Dinâmicas do Trabalho Piauiense

Monitor mensal das admissões, dos desligamentos e do saldo do emprego formal por território,
setor e ocupação no Piauí, a partir dos microdados oficiais do **Novo Caged (PDET/MTE)** e da
geografia oficial do **IBGE**.

**[Acesse o painel interativo](https://larabea.github.io/dinamicas-do-trabalho-piauiense/)** ·
[Veja os dados de outubro de 2026](https://larabea.github.io/dinamicas-do-trabalho-piauiense/?p=202610)

Projeto independente de **Lara Beatriz de Carvalho Silva**. Não é publicação oficial do MTE,
do IBGE ou do Governo do Estado do Piauí.

- Site estático: **Astro + TypeScript**, mapas com **MapLibre GL JS** (polígonos locais do IBGE,
  sem token nem provedor de mapas) e gráficos com **Apache ECharts**.
- Dados: **Python + DuckDB** para ingestão, validação e agregação. O navegador só carrega
  arquivos JSON agregados, divididos por tema e período.
- Atualização: **GitHub Actions** agendado e manual; publicação no **GitHub Pages**.
  Sem servidor, sem banco de dados, sem login, sem serviços pagos e sem credenciais.

## Situação dos dados

Posição em 9 de dezembro de 2026.

| Componente | Fonte | Situação | Cobertura |
|---|---|---|---|
| Movimentações do emprego formal | Novo Caged — PDET/MTE | Em produção | Novembro de 2024 a outubro de 2026 (24 competências), com verificação diária de novas publicações |
| Municípios e malha territorial | IBGE — APIs de Localidades e de Malhas | Em produção | 224 municípios; malha municipal de 2022 |
| Classificações de atividade e ocupação | CNAE 2.0 (IBGE) e CBO 2002 (MTE) | Em produção | Tabelas compatíveis com o leiaute do Novo Caged |
| Controle de qualidade | Validação automatizada do projeto | Aprovado | Esquema, chaves, cobertura, unidades, duplicidades e totalizações |
| Territórios de Desenvolvimento | Governo do Estado do Piauí (Lei nº 6.967/2017) | Não disponível | Composição municipal pendente de conferência na fonte oficial. As consultas por município permanecem disponíveis |
| Reconciliação com a divulgação oficial | Tabelas mensais do MTE | Não realizada | Procedimento implementado; aguarda o registro dos totais oficiais para comparação |

As datas de coleta, os arquivos processados e o resultado de cada verificação são publicados na página
[Dados e fontes](https://larabea.github.io/dinamicas-do-trabalho-piauiense/dados-e-fontes/).
A metodologia está descrita em [`docs/metodologia.md`](docs/metodologia.md).

Os dados publicados vêm exclusivamente dos arquivos oficiais.
Os dados sintéticos existem apenas nos testes automatizados e nunca são publicados.

## Como o site se atualiza

- Todo dia, às 10h17 (horário de Brasília), o workflow **Atualizar dados** procura novas
  competências no FTP do PDET. Se não houver novidade, termina sem alterar nada.
- Quando há dados novos, ele coleta, valida, roda os testes e compila o site. Só então salva os
  dados no repositório e publica. Se qualquer etapa falhar, a última versão pública continua no ar.
- Para rodar manualmente: **Actions → Atualizar dados → Run workflow**.
- O workflow **Publicar site** roda a cada push na branch `main` (testes → validação → build → deploy).

## Rodar localmente no Windows

Pré-requisitos: [Node.js 22](https://nodejs.org/), [Python 3.13](https://www.python.org/downloads/)
(marque “Add python.exe to PATH”), [Git](https://git-scm.com/) e VS Code.

1. Abra a pasta `dinamicas-do-trabalho-piauiense` no VS Code e abra um terminal
   (**Terminal → Novo terminal**, PowerShell).
2. Instale as dependências:

   ```powershell
   npm ci
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements-dev.txt
   ```

   Se o PowerShell bloquear a ativação, rode uma vez:
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
3. Inicie o site: `npm run dev` e abra
   <http://localhost:4321/dinamicas-do-trabalho-piauiense/>.
4. Para conferir a versão de produção no mesmo subcaminho do GitHub Pages:

   ```powershell
   npm run build
   python scripts/servir_subcaminho.py dist 4321
   ```

Mantenha a pasta do projeto fora do OneDrive (por exemplo, em `C:\Users\SEU_USUARIO\GitHub`)
para evitar lentidão na sincronização da pasta `node_modules`.

### Atualizar os dados manualmente (no seu computador)

```powershell
python -m pipeline.run atualizar     # coleta e valida numa área de preparação (build/staging)
python -m pipeline.run promover      # só funciona se o resultado for "atualizado"
python -m pipeline.run validar       # relatório de validação de public/data
npm run build
```

Opções: `--max 12` (competências nesta execução), `--forcar` (reprocessa sem mudança na fonte).
O FTP do PDET usa a porta 21 em modo passivo; redes corporativas costumam bloqueá-la. Nesse
caso use o workflow do GitHub. No Windows, se o `7z` não estiver instalado, o pipeline usa `py7zr`.

### Testes

```powershell
python -m playwright install chromium
python -m pytest
```

Os testes geram um espelho sintético das fontes, rodam o pipeline numa cópia temporária e sem
dados do repositório (carga, idempotência, revisão de arquivo, ausência de novidades, falha
simulada, fonte fora do ar), compilam o site e testam a interface no subcaminho
`/dinamicas-do-trabalho-piauiense/` (mapa, filtros, comparação, estados sem dados, CSV,
impressão, teclado, celular). Detalhes em [`docs/testes.md`](docs/testes.md).

## Publicar uma cópia em outra conta do GitHub

1. Crie um repositório **público** chamado `dinamicas-do-trabalho-piauiense` e envie os arquivos
   (pelo GitHub Desktop: **File → Add local repository → create a repository → Publish repository**,
   com *Keep this code private* desmarcado).
2. Em **Settings → Pages**, escolha **Source: GitHub Actions**.
3. Em **Settings → Actions → General → Workflow permissions**, marque **Read and write permissions**
   e clique em **Save**.
4. Em **Actions → Atualizar dados → Run workflow**, informe `24` em “Máximo de competências” para
   coletar a janela completa (cerca de 35 minutos).
5. O endereço publicado é `https://SEU_USUARIO.github.io/dinamicas-do-trabalho-piauiense/`. Ele
   aparece no job **deploy** do workflow e em **Settings → Pages**.

## Estrutura

```
config/          fontes.toml (endpoints, parâmetros, limites), territórios, reconciliação
pipeline/        coleta (FTP/IBGE), ingestão DuckDB, publicação, validação, orquestrador
data/            armazém versionado: Parquet agregados do PI, tabelas de referência, malha
public/data/     arquivos JSON publicados no site (gerados pelo pipeline)
src/             site Astro: páginas, scripts do painel, mapa, gráficos, ficha, estilos
tests/           espelho sintético, testes do pipeline e testes de interface (Playwright)
docs/            fontes, metodologia, dicionário de dados, testes
scripts/         servidor local no subcaminho do GitHub Pages
.github/         workflows de publicação e de atualização de dados
```

## Documentação

- [Fontes](docs/fontes.md) · [Metodologia](docs/metodologia.md) ·
  [Dicionário de dados](docs/dicionario-de-dados.md) · [Testes](docs/testes.md) ·
  [Licenças e atribuições](ATRIBUICOES.md)

## Licença

Código sob licença MIT (arquivo `LICENSE`). Dados: Novo Caged/MTE e IBGE (ver `ATRIBUICOES.md`).
Fonte para citação: “Novo Caged/MTE. Elaboração: Dinâmicas do Trabalho Piauiense”.
