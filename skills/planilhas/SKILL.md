---
name: planilhas
description: Como criar planilhas .xlsx e .csv com a tool criar_planilha — entender o objetivo, extrair dados de documento de origem, planejar colunas e fórmulas, criar e validar reabrindo o arquivo. Abrir quando o Sr Luan pedir para montar, gerar, exportar ou organizar uma planilha ou tabela.
---

# Planilhas (.xlsx e .csv)

## A tool
`criar_planilha(caminho, dados, aba="Planilha1", cabecalho=True, sobrescrever=False, delimitador=",")`
- `dados`: lista de listas (célula por célula) ou lista de dicionários (as chaves viram o cabeçalho). Pode vir como string JSON.
- Número vira número; texto começando com `=` vira fórmula; `None` deixa a célula vazia.
- No .xlsx: cabeçalho em negrito, painel congelado e filtro automático.
- Cria as pastas intermediárias. Se o arquivo existir, só sobrescreve com `sobrescrever=True`.
- `.csv` não tem negrito, filtro nem fórmula: os valores saem como texto.
- A leitura continua sendo `ler_documento` — a tool de escrita não lê nada.

**Limitação conhecida:** uma aba por arquivo. Pedido com várias abas (ex: "Resumo" + "Lançamentos") exige um arquivo por aba ou aviso ao Sr Luan de que o multi-aba ainda não existe — não prometer o que a tool não faz.

## Metodologia — nesta ordem
1. **Entenda o objetivo.** O que a planilha precisa mostrar ou calcular? Se faltar detalhe de estrutura (colunas, categorias), escolha o formato mais convencional para aquele tipo de planilha e siga — não trava a conversa pedindo algo óbvio.
2. **Documento de origem** (extrato, lista, PDF, planilha antiga): `ler_documento` primeiro e estruturar com os dados reais. Nunca inventar dado que deveria vir do documento.
3. **Planeje antes de criar:** colunas, ordem, o que é valor fixo e o que é fórmula.
4. **Crie com `criar_planilha`**, usando fórmula sempre que o valor derivar de outros: `=SOMA(B2:B10)`, `=MEDIA(B2:B10)`, `=B2/B10`, `=CONT.SE(...)`. Não digitar o resultado pronto.
5. **Valide reabrindo** com `ler_documento` e conferindo estrutura e dados. Célula com fórmula aparece VAZIA na releitura — é normal, o Excel calcula ao abrir de verdade; o que se valida é a fórmula em si.
6. **Resuma** em poucas frases: nome do arquivo, o que cada coluna calcula. Nada de célula por célula.

## Onde salvar
Caminho completo e explícito. Planilha de teste ou rascunho vai para `sandbox`. Planilha que o Sr Luan vai usar de verdade fica na pasta que ele indicar (ou Documents).

## Histórico
- 05/12/2026 — o agente `planilhas` foi descartado (criar planilha é uma chamada de tool, não um fluxo longo): `agents/prompts/planilhas.md` foi removido e a metodologia veio para cá.
