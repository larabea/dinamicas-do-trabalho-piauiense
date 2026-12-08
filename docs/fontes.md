# Fontes de dados

Configuração versionada correspondente: [`config/fontes.toml`](../config/fontes.toml).
Nenhuma fonte exige chave, token ou cadastro. Não há segredos no projeto.

> **Situação da verificação (08/12/2026).** As páginas oficiais abaixo foram consultadas
> para documentar endereços e formatos. O FTP do PDET e as APIs do IBGE **não eram
> acessíveis a partir do ambiente em que o projeto foi construído** (restrição de rede
> desse ambiente, não das fontes). Por isso o pipeline foi testado com um espelho
> sintético que reproduz a estrutura das fontes, e a primeira coleta real ocorre no
> GitHub Actions. Itens marcados com **(confirmar na 1ª execução)** dependem de
> inspeção dos arquivos reais; o pipeline falha de forma explícita se divergirem.

## 1. Novo Caged — microdados (PDET/MTE)

| Item | Valor |
|---|---|
| Página oficial | https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/acoes-e-programas/programas-projetos-acoes-obras-e-atividades/estatisticas-trabalho/microdados-rais-e-caged |
| Divulgação mensal (sumário, tabelas, notas técnicas) | https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/acoes-e-programas/programas-projetos-acoes-obras-e-atividades/estatisticas-trabalho/novo-caged |
| Método de coleta | Download automatizado por **FTP anônimo**, modo passivo, porta 21 (`ftplib`), com `MLSD` e alternativa `NLST`+`SIZE`+`MDTM` |
| Endereço | `ftp://ftp.mtps.gov.br/pdet/microdados/NOVO CAGED/` |
| Estrutura | `{base}/{AAAA}/{AAAAMM}/CAGEDMOV{AAAAMM}.7z`, `CAGEDFOR{AAAAMM}.7z`, `CAGEDEXC{AAAAMM}.7z` |
| Formato | `.7z` contendo um `.txt` delimitado por `;`, codificado em UTF-8 (conforme a página oficial), com cabeçalho |
| Autenticação | Não exige (login anônimo) |
| Paginação | Não se aplica (um arquivo por tipo e competência) |
| Período | Novo Caged desde janeiro de 2020; o projeto mantém janela inicial de 24 competências, ampliável |
| Unidade | Registro de movimentação (admissão `saldomovimentação = 1`, desligamento `= −1`) |
| Leiaute e tabelas de códigos | Planilha “Layout Novo Caged Movimentação” na pasta base (localizada por padrão de nome) **(confirmar na 1ª execução)** |
| Cadência | Mensal, conforme calendário do MTE |
| Limites e cortesia | Downloads sequenciais, pausa de 2 s entre arquivos, até 4 tentativas com espera progressiva (5 s, 15 s, 45 s) |

Campos usados (nomes normalizados sem acento): `competenciamov`, `uf`, `municipio`,
`secao`, `subclasse`, `saldomovimentacao`, `cbo2002ocupacao`. O pipeline verifica a
presença desses campos em todo arquivo e **reprova o lote** se faltar algum
(evita interpretar silenciosamente um leiaute alterado).

Significado dos arquivos (leiaute e notas do MTE): `CAGEDMOV` = movimentações declaradas
no prazo; `CAGEDFOR` = declaradas fora do prazo, referentes a competências anteriores;
`CAGEDEXC` = movimentações excluídas, referentes a competências anteriores.

Detecção de revisão: a “assinatura” de cada arquivo é `tamanho:data de modificação`
informados pelo FTP. Mudou a assinatura, o arquivo é baixado e reprocessado.

## 2. IBGE — API de Localidades v1

| Item | Valor |
|---|---|
| Documentação | https://servicodados.ibge.gov.br/api/docs/localidades |
| Endpoint | `GET https://servicodados.ibge.gov.br/api/v1/localidades/estados/22/municipios` |
| Parâmetros | Nenhum obrigatório (`orderBy`, `view` opcionais, não usados) |
| Campos usados | `id` (código de 7 dígitos), `nome` |
| Autenticação / paginação | Não exige / não há |
| Validação | 224 municípios, códigos únicos de 7 dígitos iniciados por 22, prefixos de 6 dígitos únicos |

## 3. IBGE — API de Malhas v3

| Item | Valor |
|---|---|
| Documentação | https://servicodados.ibge.gov.br/api/docs/malhas?versao=3 |
| Endpoint | `GET https://servicodados.ibge.gov.br/api/v3/malhas/estados/22` |
| Parâmetros | `periodo=2024` (alternativos 2023 e 2022 se a API recusar), `intrarregiao=municipio`, `qualidade=intermediaria`, `formato=application/vnd.geo+json` (enviado codificado: `application%2Fvnd.geo%2Bjson`) |
| Campo de código | `codarea` **(confirmar na 1ª execução; o pipeline também aceita `id`/`CD_MUN`)** |
| Pós-processamento | `mapshaper -simplify 12% keep-shapes` (preserva a topologia entre vizinhos) e precisão de 5 casas decimais |
| Versionamento | `data/geo/municipios_pi.geojson` + `municipios_pi.meta.json` (URL, período da malha, hash do bruto e do publicado, data de coleta) |
| Validação | Uma feição por município da lista do IBGE, nenhuma geometria vazia |

## 4. IBGE — API CNAE v2 (divisões)

| Item | Valor |
|---|---|
| Documentação | https://servicodados.ibge.gov.br/api/docs/cnae?versao=2 |
| Endpoint | `GET https://servicodados.ibge.gov.br/api/v2/cnae/divisoes` |
| Campos usados | `id`, `descricao`, `secao.id`, `secao.descricao` |
| Uso | Descrições das divisões CNAE (dois primeiros dígitos da subclasse); seções, se o leiaute não trouxer a tabela |

## 5. Territórios de Desenvolvimento do Piauí

Base legal identificada: Lei Complementar estadual nº 87/2007 e Lei estadual nº 6.967/2017.
A composição municipal **não foi verificada** na fonte oficial do Estado (sítios da Seplan-PI
e da Assembleia Legislativa inacessíveis no ambiente de construção). Conforme a regra do
projeto, o filtro territorial está **desabilitado com justificativa** e o recorte municipal
permanece disponível. Para habilitar, siga as instruções em
[`config/territorios_desenvolvimento.toml`](../config/territorios_desenvolvimento.toml).

## 6. Reconciliação com a publicação oficial

Registre em [`config/reconciliacao_oficial.csv`](../config/reconciliacao_oficial.csv) os totais
do Piauí da tabela oficial do MTE (“Tabelas.xlsx” da divulgação mensal), indicando a série
(`sem_ajustes` para o número divulgado no próprio mês; `com_ajustes` quando a tabela informa
ajustes até determinada competência), a versão e a URL. Cada execução compara e registra as
diferenças no manifesto e na página “Dados e fontes”.
