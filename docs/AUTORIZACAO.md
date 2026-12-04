# Autorização — Fluxo Único da AILA

**Fonte canônica de verdade sobre confirmação.** Qualquer outra menção em READMEs, prompts ou notas está sujeita a esta. Implementação real: `core/autorizacao.py`.

## Regra única (24/08/2026 — decisão do Sr Luan)

1. **Ação avulsa pedida pelo Sr Luan** → executa direto, sem pedir confirmação. Proteção comportamental: só pede autorização quando a AILA age por iniciativa própria.
2. **Projeto (múltiplas ações)** → apresenta plano completo → 1 confirmação "sim" via `aprovar_tarefa()` → executa TUDO sem confirmar individualmente → persiste até `finalizar_projeto_aprovado()`.
3. **CONHECIMENTO-IA** → zona livre, sem confirmação.
4. **Leitura (ler, listar)** → sempre livre.
5. **Antes de alterar/criar/deletar algo** → explica o plano antes de agir.
6. **Comandos arriscados** → avisa o risco, decisão final do Sr Luan.

## Onde vive

| Camada | Arquivo |
|---|---|
| Implementação | `core/autorizacao.py` |
| Re-export compat | `tools/system_tools.py`, `tools/aprovacao_tools.py` |
| Regra no prompt | `core/prompts/regras.md` |
| Histórico de decisões | `docs/regras_antigas.md` |

## Regras antigas (arquivadas)

Ver `docs/regras_antigas.md` — não devem mais ser seguidas nem citadas como ativas.
