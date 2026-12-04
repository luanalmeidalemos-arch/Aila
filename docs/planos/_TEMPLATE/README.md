# Template de plano

Copie esta pasta para `docs/planos/<slug>/` e preencha. `_TEMPLATE` nunca é
um plano — não edite os arquivos aqui para um projeto específico.

## Arquivos e quando existem

| Arquivo | Obrigatório | Quando |
|---|---|---|
| `plano.md` | sempre | sempre |
| `para_luan.md` | sempre | sempre |
| `design.md` | só com tela | o projeto tem tela, página ou formulário |
| `contexto/<assunto>.md` | só se precisar | informação de fora do pedido, uma por assunto |

## Tópicos obrigatórios do `plano.md`

Objetivo · Fora do escopo · Decisões travadas · Onde desenvolver ·
O que ler · Etapas (em ordem) · Riscos

## Regras que o validador cobra

- Status: `RASCUNHO` ou `PRONTO PARA APROVAÇÃO`, na primeira linha.
- Etapas numeradas 1, 2, 3... sem furo nem repetição.
- Cada etapa com Dono, Entregar, Pronto quando, Leia e Depende de.
- "Pronto quando" observável de fora — nunca "funciona corretamente".
- Caminhos completos (com drive), iguais aos da tabela "O que ler".
- Nenhum código, contrato de API ou script de teste no plano.
- `design.md` presente se houver tela; ausente se não houver.

## Validação antes de fechar

```
python tools/validar_plano.py docs/planos/<slug>
```

Sai com código 0 se está tudo certo, 1 se há erro. Os avisos não bloqueiam.
