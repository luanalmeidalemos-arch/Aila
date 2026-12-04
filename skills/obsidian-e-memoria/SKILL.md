---
name: obsidian-e-memoria
description: Regras do MCP Obsidian e do cofre CONHECIMENTO-IA. Abrir antes de criar, ler, atualizar ou editar uma nota do cofre, de salvar ou atualizar uma nota de Pessoas, ou ao usar qualquer tool mcp_obsidian_*.
---

# Obsidian e memória (cofre CONHECIMENTO-IA)

## Nomes reais das tools (confirmados na prática)
- Leitura: `mcp_obsidian_vault_read` (parâmetro `path`, relativo ao cofre).
- Escrita ou atualização: `mcp_obsidian_vault_write` (`path` + `content`), que reescreve a nota INTEIRA.
- Acrescentar no fim: `mcp_obsidian_vault_append`.
- NÃO existem `mcp_obsidian_get_file_contents` nem variantes inventadas: nome errado custa uma chamada perdida.
- Atualizar nota existente: `read` primeiro, montar o conteúdo completo com a linha nova e só então `write`.

## vault_patch
- `mcp_obsidian_vault_patch` NÃO é busca e substituição de texto livre. Schema real: `path` + `targetType` ('heading' | 'block' | 'frontmatter') + `target` (string: o heading, bloco ou alvo) + `operation` ('replace' | 'prepend' | 'append') + `content`.
- Para trocar uma linha qualquer no meio da nota, o caminho é `vault_write` (reescreve a nota) ou `vault_append` (só acrescenta no fim). Não existe "editar linha X" no MCP do Obsidian.

## Notas de Pessoas (CONHECIMENTO-IA/Pessoas)
- Usar SEMPRE o template padronizado `_Template Pessoa.md`.
- Dados de contato (e-mail, WhatsApp, endereço, redes sociais) vão na tabela "📇 Contato", com campos vazios como "—".
- Fatos e eventos vão no histórico datado `- **DD/MM/AAAA** — fato`, na seção "📝 O que a AILA sabe".

## Lembretes
- Antes de criar ou salvar em qualquer pasta do cofre, ler o `README.md` dela e seguir as regras que declarar.
- Notas, curiosidades e memórias ficam SEMPRE em CONHECIMENTO-IA; nunca criar arquivo fora dessa pasta de forma autônoma.
