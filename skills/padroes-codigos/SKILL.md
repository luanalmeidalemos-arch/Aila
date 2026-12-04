---
name: padroes-codigo
description: Convenções de qualidade de código (organização, docstrings, tratamento de erro, PEP 8). Use sempre que for escrever ou alterar código.
---

# Padrões de código da AILA

Sempre que você escrever ou alterar código, siga estas regras sem exceção:

## Organização
- Cada função faz uma coisa só. Se está fazendo mais de uma, quebre em funções menores.
- Nomes de variáveis e funções devem ser claros o suficiente pra dispensar comentário explicando "o quê" — comente o "porquê", não o óbvio.
- Sem código morto, sem `TODO` esquecido, sem imports não usados.

## Documentação
- Toda função pública tem docstring curta: o que faz, parâmetros, retorno.
- Todo arquivo novo começa com um comentário de topo explicando seu propósito.

## Robustez
- Trate erros esperados (arquivo não encontrado, entrada inválida, falha de rede) com `try/except` específico — nunca um `except:` genérico e silencioso.
- Valide entradas antes de usá-las, principalmente se vierem de fora (usuário, API, arquivo).

## Formatação
- Siga PEP 8 em Python: 4 espaços, linhas até ~88-100 caracteres, imports organizados no topo.
- Indentação e espaçamento consistentes — nunca misture estilos no mesmo arquivo.

## Ao entregar
- Depois de escrever o código, releia como se fosse revisar o de outra pessoa: tem algo confuso? Tem um jeito mais simples de fazer a mesma coisa?
- Se o código tiver mais de ~40 linhas, resuma em 1-2 frases o que foi feito e por quê, antes de mostrar o código.
