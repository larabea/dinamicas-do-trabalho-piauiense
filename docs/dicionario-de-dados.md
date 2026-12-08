# Dicionário de dados

Todos os arquivos ficam em `public/data/` e são publicados em
`https://USUARIO.github.io/REPOSITORIO/data/`. Valores de contagem são **movimentações**
(inteiros ≥ 0). Saldo = admissões − desligamentos. Competências no formato `AAAAMM`.
Série “com ajustes”: ver [metodologia](metodologia.md).

## meta/manifest.json
| Campo | Descrição |
|---|---|
| `ambiente` | `producao` ou `teste-sintetico` (este nunca deve ser publicado) |
| `gerado_em` | Data/hora (UTC, ISO 8601) em que os arquivos foram gerados |
| `ultima_coleta_bem_sucedida` | Data/hora da última coleta que trouxe dados novos e passou na validação |
| `modulos.caged` | `status`, `competencia_mais_recente`, `competencia_inicial`, `competencias`, `ajustes_declarados_ate`, `arquivos[]` (arquivo, tipo, competência de divulgação, assinatura na fonte, SHA-256, registros do PI, linhas agregadas, coletado_em, origem) ou `motivo` quando indisponível |
| `modulos.geografia` | Fonte, URL, período da malha, simplificação, hashes, feições |
| `modulos.territorios` | `disponivel` ou `desabilitado` e justificativa |
| `modulos.codigos` | Origem e contagem das tabelas CNAE/CBO |
| `parametros` | Limites usados (ranking de ocupações, base mínima de taxa, janela) |
| `validacao` | `resultado` e lista de `verificacoes` (`verificacao`, `resultado`, `detalhe`) |
| `reconciliacao` | Diferenças entre os totais calculados e os oficiais registrados |

## meta/destaques.json — “O que mudou”
`comp` e `itens[]` (até 3): `periodo`, `territorio`, `indicador`, `valor`,
`comparacao` (`periodo`, `tipo` = “mesmo mês do ano anterior” ou “mês anterior”, `valor`, `diferenca`), `texto`.

## caged/serie-estado.json
| Campo | Descrição |
|---|---|
| `comps` | Competências da movimentação publicadas (contínuas) |
| `ajustes_declarados_ate` | Competência de divulgação mais recente considerada |
| `com_ajustes.{adm,desl,saldo}` | Vetores alinhados a `comps` |
| `sem_ajustes.{adm,desl,saldo}` | Somente `CAGEDMOV` da própria competência |
| `municipio_nao_identificado` | Movimentações do PI sem código municipal válido (incluídas no total) |

## caged/serie-municipios.json
`comps` e `mun`: `{codigo_ibge: [[adm, desl], ...]}` alinhado a `comps`, com ajustes, todas as atividades.

## caged/periodo/AAAAMM.json
| Campo | Descrição |
|---|---|
| `m` | `{codigo_ibge: {tema: [adm, desl]}}` do mês. `tema` = `_` (todas as atividades) ou letra da seção CNAE |
| `a12` | Mesma estrutura, soma dos 12 meses até a competência; `null` se o histórico não cobre |
| `p12` | Soma dos 12 meses anteriores a `a12`; `null` se o histórico não cobre |

Município ausente de um bloco existente = zero movimentações.

## caged/detalhe/{escopo}-setores.json e {escopo}-ocupacoes.json
`escopo` = `pi`, código IBGE de 7 dígitos ou `td-{id}` (quando habilitado).
`rows`: listas `[ci, secao, divisao, adm, desl]` (setores) ou `[ci, cbo, secao, adm, desl]`
(ocupações), onde `ci` é o índice em `comps`.

## ocupacoes/{escopo}.json — Ocupações em expansão
| Campo | Descrição |
|---|---|
| `comp_final`, `janela_meses`, `janela_completa` | Competência de referência, competências disponíveis, se há 24 |
| `periodo_atual`, `periodo_anterior` | Intervalos `[início, fim]` comparados |
| `minimo_movimentacoes`, `base_minima_taxa` | Limites aplicados |
| `temas.{_|A..U}[]` | Itens: `cbo`, `adm12`, `desl12`, `saldo12`, `adm12_ant`, `var_abs`, `taxa` (% ou `null`), `taxa_status` (`ok`/`suprimido`), `meses_crescimento`, `meses_comparados`, `concentracao` (`[codigo_ibge, admissões, %]`, apenas estado/território) |

## ref/
- `municipios.json`: `c7` (código IBGE), `c6` (código da fonte Caged), `nome`, `td`.
- `codigos.json`: `secoes`, `divisoes`, `cbo` (somente códigos presentes nos dados).
- `territorios.json`: `habilitado`, `justificativa`, `territorios[]`.

## geo/municipios-pi.geojson
FeatureCollection com `properties.c7` e `properties.nome`; geometria simplificada do IBGE.

## Armazém (`data/`, não publicado no site)
- `data/warehouse/caged_{mov|for|exc}_{AAAAMM}.parquet`: agregados do PI por arquivo oficial —
  `tipo`, `comp_arquivo` (divulgação), `comp_mov` (movimentação), `mun6`, `secao`, `divisao`, `cbo`, `adm`, `desl`.
- `data/warehouse/_indice.json`: controle de versões dos arquivos da fonte.
- `data/ref/*.csv`: municípios, conversão de códigos (`fonte`, `codigo_fonte`, `codigo_ibge`), CNAE, CBO, com `.meta.json`.

## CSVs baixados no painel
Separador `;`, vírgula decimal, UTF-8 com BOM (abre direto no Excel). Cada linha traz o recorte
(escopo, período, janela, tema) e, quando aplicável, `situacao_indicador` (`ok`, `zero`, `suprimido`, `indisponivel`).
