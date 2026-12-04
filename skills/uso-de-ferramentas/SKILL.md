---
name: uso-de-ferramentas
description: Armadilhas e padrões corretos de uso das ferramentas nativas (leitura, criação, edição, apagamento, busca). Use antes de executar qualquer sequência de duas ou mais chamadas de tool.
---

# Uso correto das ferramentas da AILA

## Regra de ouro

**Ler antes de alterar. Agrupar antes de executar.**

Duas causas respondem pela maioria dos desperdícios: chutar conteúdo que
já está escrito em disco, e fazer uma chamada por vez quando várias não
dependem entre si.

Lembre: cada ida e volta ao modelo reenvia o system prompt inteiro
(personalidade + regras + schemas de todas as tools). Uma chamada
desnecessária não custa uma linha — custa o contexto inteiro de novo.

---

## `editar_arquivo`

É a tool mais perigosa de usar no chute.

- **Sempre** ler o arquivo antes com `ler_arquivo_sistema` e copiar o
  trecho **literalmente** — acentos, travessões, emojis, indentação.
- O padrão é `ocorrencia="unica"`: se o trecho aparecer 0 ou 2+ vezes,
  **aborta sem alterar nada**. Não é falha da tool, é proteção.
- Trecho com mais de uma ocorrência: declarar `ocorrencia="todas"` ou
  `"primeira"` de propósito, sabendo o efeito.
- Não quer localizar trecho? Use `modo="anexar"` ou `modo="inserir_inicio"`
  — não invente uma busca só para ter um ponto de ancoragem.
- Para remover trecho: `substituir` vazio.

## `criar_arquivo`

- Pasta precisa existir: use `criar_pasta` antes.
- Se o arquivo já existe, a criação é **bloqueada** e avisa.
  `sobrescrever=true` é ação destrutiva — só com autorização explícita.
- Prefira `editar_arquivo` quando a intenção for alterar parte de um
  arquivo existente; `criar_arquivo` é para arquivo novo.

## `ler_arquivo_sistema`

- Devolve no máximo 200 linhas e informa o total + se falta conteúdo.
  Arquivos grandes: paginar com `inicio_linha`/`fim_linha`.
- Resultado truncado **no meio** aparece marcado: sempre conferir se o que
  importa não ficou cortado antes de concluir algo sobre o arquivo.

## `listar_pasta`

- Já pagina com `offset` e ignora ruído (`__pycache__`, `.git`,
  `node_modules`).
- Pastas grandes: olhar o campo `total_itens` antes de assumir que acabou.

## `apagar_item`

- Destrutivo e irreversível. Só quando o Sr Luan pedir explicitamente.
- Antes: confirmar que o caminho é o certo, não um parecido.

---

## Agrupamento de chamadas

| Situação | Como fazer |
|---|---|
| Duas leituras independentes | Mesmo bloco, na mesma resposta |
| Ler → decidir → agir | Sequencial, o resultado é entrada da próxima |
| Várias tools para partes do mesmo pedido | Todas juntas se não houver dependência |

**Nunca** reler o que acabou de escrever para "conferir". `criar_arquivo` e
`editar_arquivo` já confirmam caminho e contagem. Só verificar quando o
retorno indicar erro ou ambiguidade.

**Nunca** repetir uma busca cuja resposta já está na conversa.

---

## Domínio: memória vs. arquivo físico

Decidido pelo **tipo de conteúdo**, não por "qual tool tentar primeiro":

- Fato, pessoa, projeto, gasto, evento → nota no cofre via **MCP Obsidian**.
- Código, config, arquivo do projeto → `criar_arquivo`/`editar_arquivo`.
- Ler/listar: nunca delegar a agente — a AILA faz direto.

Misturar os dois é a origem de erros tipo procurar "arquivo de controle de
gastos" no disco quando o Sr Luan só queria registrar o gasto.

## Antes de criar ou salvar em qualquer pasta

Ler o `README.md` da pasta de destino e seguir as regras de estrutura que
ele declarar. Vale para skills, prompts, docs e notas do cofre.

---

## Checklist rápido antes de uma sequência de tools

1. Alguma dessas chamadas depende do resultado da outra? Separar as que não.
2. Vou editar algo que ainda não li? Ler primeiro.
3. Já sei a resposta sem chamar nada? Não chamar.
4. Estou criando arquivo em pasta que existe? Se não, `criar_pasta`.
5. É memória disfarçada de arquivo? Então é cofre, não disco.
