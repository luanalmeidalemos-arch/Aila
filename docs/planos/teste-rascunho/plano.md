Status: RASCUNHO
# Teste de rascunho

## Objetivo
Projeto fictício, criado só para conferir como o card de status **RASCUNHO**
aparece na tela de Projetos do painel. Não existe código, não existe pasta em
`projetos_raiz` e nada aqui deve ser executado.

## Fora do escopo
- Qualquer implementação, arquivo de código ou dependência.
- Aprovar, orquestrar ou entrar no fluxo de agentes.

## Estado
- `plano.md`: existe (este arquivo), é o que define o status.
- Fases seguintes (`para_luan.md`, `design.md`, `tecnico_back.md`,
  `tecnico_front.md`): só `para_luan.md` foi criado, para o card mostrar
  documento além do plano.

## Como apagar
Excluir a pasta `docs\planos\teste-rascunho`. O card desaparece no próximo
`GET /api/projetos?forcar=true` (sem forçar, o cache em memória segura 60 s).
