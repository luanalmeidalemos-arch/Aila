"""
tools/aprovacao_tools.py — Re-export de core.autorizacao (compatibilidade).
As functions reais e schemas vivem em core.autorizacao.py.
"""

from core.autorizacao import (
    confirmar as _confirmar,
    AutorizacaoNecessaria,
    MODO_OPERACAO,
    definir_modo,
)

# Schemas (formato function-calling para a LLM)
aprovar_tarefa_schema = {
    "type": "function",
    "function": {
        "name": "aprovar_tarefa",
        "description": "Pede UMA confirmacao para aprovar um plano completo. Depois de aprovada, TODAS as acoes sensiveis executam sem confirmar individualmente — a autorizacao persiste ate finalizar_projeto_aprovado().",
        "parameters": {
            "type": "object",
            "properties": {
                "plano": {"type": "string", "description": "Descricao clara e completa do que sera feito."},
            },
            "required": ["plano"],
        },
    },
}

finalizar_projeto_aprovado_schema = {
    "type": "function",
    "function": {
        "name": "finalizar_projeto_aprovado",
        "description": "Encerra o modo projeto aprovado. Acoes sensiveis voltam a pedir confirmacao individual.",
        "parameters": {"type": "object", "properties": {}},
    },
}

def aprovar_tarefa(plano: str) -> str:
    """Delega para core.autorizacao.aprovar_projeto()."""
    from core.autorizacao import aprovar_projeto
    return aprovar_projeto(plano)

def finalizar_projeto_aprovado() -> str:
    """Delega para core.autorizacao.finalizar_projeto()."""
    from core.autorizacao import finalizar_projeto
    return finalizar_projeto()