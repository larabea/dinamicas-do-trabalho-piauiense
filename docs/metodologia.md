# Metodologia

A versão para leitura está na página **Metodologia** do site (`src/pages/metodologia.astro`).
Este documento registra as regras de processamento para manutenção.

## Fluxo
1. `pipeline.run atualizar` copia `data/` e `public/data/` para `build/staging/` (área de preparação).
2. Coleta a lista de municípios e a malha do IBGE. Se a fonte estiver fora do ar, mantém a versão anterior.
   Se o conteúdo bruto não mudou (mesmo SHA-256), mantém os metadados anteriores.
3. Lista os arquivos do Novo Caged no FTP; seleciona as últimas `janela_inicial_competencias`
   competências com `CAGEDMOV` e, dentro delas, os arquivos novos ou com assinatura alterada.
   Processa no máximo `max_competencias_por_execucao` competências, da mais recente para a mais antiga.
4. Para cada arquivo: extrai o `.txt`, verifica as colunas obrigatórias, filtra `uf = 22` com DuckDB,
   valida `saldomovimentação ∈ {1, −1}` e `competênciamov` válida, agrega e grava um Parquet
   determinístico por arquivo oficial (reprocessar substitui, nunca acumula).
5. Gera os JSON publicados, valida (esquema, chaves, cobertura, unidades, duplicatas, totalização)
   e escreve o manifesto. Qualquer reprovação encerra com código 1.
6. Sem novidades na fonte: encerra com `sem_novidades` (código 0) sem alterar nada.
7. No GitHub Actions, somente com `atualizado`: `promover` → testes → validação → build →
   commit de `data/` e `public/data/` → publicação no Pages. Falha em qualquer etapa preserva a última versão pública.

## Regra de ajuste
Para a competência da movimentação *M*:

```
com_ajustes(M) = MOV(M) + Σ_D FOR(D)[competênciamov = M] − Σ_D EXC(D)[competênciamov = M]
sem_ajustes(M) = MOV(M)
```

para todas as competências de divulgação *D* já processadas. As exclusões subtraem tanto
admissões quanto desligamentos, conforme o sinal do registro excluído.

## Códigos territoriais
O Caged usa 6 dígitos; a tabela `data/ref/conversao_codigos.csv` converte para o código IBGE
de 7 dígitos. Códigos sem correspondência entram no total estadual como “município não identificado”.

## Indicadores
- Admissões, desligamentos e saldo: mês ou soma de 12 meses.
- Saldo acumulado em 12 meses: soma móvel.
- Comparação: mesmo período do ano anterior (12 competências antes).
- Decomposição: variação do saldo por seção CNAE (ou divisão, com tema) entre o período e o mesmo período do ano anterior.
- Variação das admissões em 12 meses (mapa): suprimida quando a base < `base_minima_taxa_mapa`.

## Ocupações em expansão
Ver `config/fontes.toml` (`[ocupacoes]`) e a página Metodologia. Limites padrão: 100 movimentações
em 12 meses (estado), 50 (território), 30 (município); taxa com base mínima de 30 admissões;
5 municípios na concentração. Ordenação por variação absoluta das admissões.

## Estados dos dados
`zero` (sem movimentação), `indisponivel` (competência/janela sem dados), `suprimido` (base insuficiente).
