# Dinâmicas do Trabalho Piauiense

Monitor mensal das admissões, dos desligamentos e do saldo do emprego formal por território, setor e ocupação no Piauí, a partir dos microdados oficiais do Novo Caged (PDET/MTE) e da geografia oficial do IBGE.

**[Acesse o painel interativo](https://larabea.github.io/dinamicas-do-trabalho-piauiense/)** · [Veja os dados de outubro de 2026](https://larabea.github.io/dinamicas-do-trabalho-piauiense/?p=202610)

Projeto independente de Lara Beatriz de Carvalho Silva. Não é publicação oficial do MTE, do IBGE ou do Governo do Estado do Piauí.
Monitor mensal das admissões, dos desligamentos e do saldo do emprego formal por território,
setor e ocupação no Piauí, a partir dos microdados oficiais do **Novo Caged (PDET/MTE)** e da
geografia oficial do **IBGE**.

Projeto independente de **Lara Beatriz de Carvalho Silva**. Não é publicação oficial do MTE,
do IBGE ou do Governo do Estado do Piauí.

- Site estático: **Astro + TypeScript**, mapas com **MapLibre GL JS** (polígonos locais do IBGE,
  sem token nem provedor de mapas) e gráficos com **Apache ECharts**.
- Dados: **Python + DuckDB** para ingestão, validação e agregação. O navegador só carrega
  arquivos JSON agregados, divididos por tema e período.
- Atualização: **GitHub Actions** agendado e manual; publicação no **GitHub Pages**.
  Sem servidor, sem banco de dados, sem login, sem serviços pagos e sem credenciais.

## Situação desta entrega

| Módulo | Situação |
|---|---|
| Site, painel, ocupações em expansão, ficha de impressão, CSV, URL compartilhável | Pronto e testado com dados sintéticos de teste |
| Pipeline (FTP PDET → DuckDB → JSON, validação, manifesto, falha segura) | Pronto e testado com um espelho sintético que reproduz a estrutura do FTP |
| **Dados reais do Novo Caged** | **Ainda não coletados.** O FTP do PDET não era acessível no ambiente de construção. A primeira coleta roda no GitHub Actions (passo 4 abaixo). Até lá o site mostra o estado “indisponível” |
| **Malha e municípios do IBGE** | **Ainda não coletados** (mesmo motivo). Vêm na primeira execução do workflow |
| Territórios de Desenvolvimento | **Desabilitado com justificativa**: composição municipal não verificada na fonte oficial do Estado. Ver `config/territorios_desenvolvimento.toml` |
| Reconciliação com a tabela oficial do MTE | Mecanismo pronto; depende de registrar os totais oficiais em `config/reconciliacao_oficial.csv` |

Nenhum número real foi inventado: o repositório não contém observações do Caged até a primeira
coleta. Os dados sintéticos existem apenas nos testes e nunca são publicados.

## Rodar localmente no Windows

Pré-requisitos: [Node.js 22](https://nodejs.org/), [Python 3.13](https://www.python.org/downloads/)
(marque “Add python.exe to PATH”), [Git](https://git-scm.com/) e VS Code.

1. Descompacte o ZIP, abra a pasta `dinamicas-do-trabalho-piauiense` no VS Code e abra um
   terminal (**Terminal → Novo terminal**, PowerShell).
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

Os testes geram um espelho sintético das fontes, rodam o pipeline numa cópia temporária do
repositório (carga, idempotência, revisão de arquivo, ausência de novidades, falha simulada,
fonte fora do ar), compilam o site e testam a interface no subcaminho
`/dinamicas-do-trabalho-piauiense/` (mapa, filtros, comparação, estados sem dados, CSV,
impressão, teclado, celular). Resultados desta entrega: [`docs/testes.md`](docs/testes.md).

## Publicar no GitHub Pages

1. Crie um repositório **público** chamado `dinamicas-do-trabalho-piauiense` (sem README inicial).
2. Na pasta do projeto:

   ```powershell
   git init -b main
   git add .
   git commit -m "Versão inicial"
   git remote add origin https://github.com/SEU_USUARIO/dinamicas-do-trabalho-piauiense.git
   git push -u origin main
   ```

3. No GitHub, em **Settings → Pages**, escolha **Source: GitHub Actions**. Em
   **Settings → Actions → General → Workflow permissions**, marque **Read and write permissions**
   (o workflow de dados versiona os arquivos atualizados).
4. Em **Actions → Atualizar dados → Run workflow**, rode a primeira coleta. Cada execução processa
   até 6 competências (configurável em `config/fontes.toml` ou no campo do formulário); repita até
   completar a janela de 24 competências, ou informe `24` no campo “Máximo de competências”.
   Depois disso, a execução diária só processa novidades.
5. O endereço publicado é `https://SEU_USUARIO.github.io/dinamicas-do-trabalho-piauiense/`. Ele
   aparece no job **deploy** do workflow e em **Settings → Pages**.

O workflow **Publicar site** roda a cada push na `main` (testes → validação → build → deploy).
O workflow **Atualizar dados** só versiona e publica se a coleta, a validação, os testes e o build
passarem. Se a fonte não publicou nada novo, termina sem alterar o site; se algo falhar, a última
versão pública continua no ar.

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
Código sob licença MIT. Dados: Novo Caged/MTE e IBGE (ver `ATRIBUICOES.md`).
