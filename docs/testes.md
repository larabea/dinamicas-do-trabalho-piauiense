# Testes executados nesta entrega (08/12/2026)

Ambiente de construção: Linux, Node 22.23, Python 3.13, Astro 7.4.14, MapLibre GL JS 6.21.0,
ECharts 6.1.0, DuckDB 2.0.1, Chromium (Playwright 1.63). Resultado: **20 testes aprovados**,
`tsc --noEmit` sem erros, build de produção aprovado.

## O que foi testado com dados reais
- Nada do Novo Caged e nada do IBGE. O FTP do PDET e as APIs do IBGE estavam bloqueados pela
  rede desse ambiente. O repositório sai sem dados coletados, e o site mostra o estado “indisponível”.
  Esse estado também foi testado (`test_estado_inicial_indisponivel`).

## O que foi testado com o espelho sintético (`tests/fixtures/gerar_sintetico.py`)
Um espelho local reproduz a estrutura do FTP: pastas `AAAA/AAAAMM`, arquivos `.7z` com `.txt`
em UTF-8 delimitado por `;`, cabeçalho com acentos, registros de outra UF, declarações fora do prazo
e exclusões, além de uma planilha de leiaute e respostas no formato das APIs do IBGE. Os valores
são aleatórios e fictícios (224 municípios fictícios numa grade de quadrados).

| Teste | Verifica |
|---|---|
| `test_carga_completa` | 26 competências na fonte → janela de 24 processada; validação aprovada; série com ajustes ≠ sem ajustes; filtro de UF; limites do ranking e supressão da taxa |
| `test_validar_cli` | Esquema, chaves, cobertura, unidades, duplicatas e totalizações (município, seção, detalhe) |
| `test_idempotencia_e_sem_novidades` | Reexecução sem novidade termina com `sem_novidades`; reprocessamento forçado gera arquivos idênticos (SHA-256) e não duplica registros |
| `test_revisao_de_arquivo` | Um `CAGEDFOR` republicado é detectado pela assinatura e só ele é reprocessado |
| `test_falha_preserva_ultima_versao` | Falha simulada (7z corrompido numa competência nova): saída 1, `promover` recusado, `public/data` intacto |
| `test_fonte_fora_do_ar` | FTP e IBGE inacessíveis: falha explícita, versão pública preservada |
| `test_territorios_incompletos_sao_rejeitados` | A composição dos Territórios de Desenvolvimento é recusada se faltar município |
| `test_home_carrega_no_subcaminho` | Site servido em `/dinamicas-do-trabalho-piauiense/` sem 404 nem erro de console; “O que mudou” com 3 destaques; mapa renderizado; legenda com zero, suprimido e indisponível; tabela com 224 linhas |
| `test_busca_selecao_url_e_limpar` | Busca por nome, seleção, filtros salvos na URL, reabertura pela URL, limpar com um clique |
| `test_clique_no_mapa` | Clique num polígono seleciona o município |
| `test_comparacao_ate_tres` | Até 3 municípios, botão bloqueado no 4º, gráfico e tabela de comparação, remoção |
| `test_estados_sem_dado_e_mapas_lado_a_lado` | Indisponível, suprimido e zero distintos; dois mapas com a mesma escala; janela de 12 meses sem histórico |
| `test_csv_do_recorte` | CSV do recorte com 224 linhas, tema aplicado, nomes de arquivo com o recorte |
| `test_ocupacoes_em_expansao` | Aba com aviso metodológico, ranking, meses com crescimento, concentração municipal, CSV |
| `test_demonstracao_principal` | Município → atividade que mais contribuiu → ocupações em expansão → ficha com evidências, sem menu; botão “Imprimir / salvar em PDF” oculto na impressão; PDF gerado |
| `test_teclado_e_acessibilidade` | Link “pular para o conteúdo”, abas por setas, todos os campos com rótulo |
| `test_celular` | Viewport de 390 px: filtros recolhidos e sem rolagem horizontal |
| `test_paginas_secundarias` | Metodologia e Dados e fontes no subcaminho |

## O que depende da primeira execução no GitHub Actions
- Coleta real do FTP do PDET (inclui confirmar o nome da planilha de leiaute e o campo `codarea` da malha).
- Coleta real das APIs do IBGE (municípios, malha 2024, divisões CNAE).
- Reconciliação: registrar os totais oficiais em `config/reconciliacao_oficial.csv`.

## O que ficou pendente
- Territórios de Desenvolvimento: composição oficial não verificada; o filtro está desabilitado com justificativa.
- Nenhum módulo depende de credencial.
