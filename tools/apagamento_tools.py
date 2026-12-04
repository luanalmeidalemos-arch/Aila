"""
tools/apagamento_tools.py — Tool de apagamento (arquivo/pasta).

Movido de system_tools.py (13/09/2026) como parte da separação de
leitura/criação/edição/apagamento em módulos próprios.

Comportamento mantido idêntico ao original por decisão do Sr Luan:
sem bloqueio extra para pastas vitais do próprio código (core/,
agents/, tools/) por enquanto — ele quer pensar melhor sobre isso
antes de adicionar essa proteção.
"""

import os
import shutil

from core.autorizacao import confirmar as _confirmar

# ---------------------------------------------------------------------------
# apagar_item — apaga arquivo ou pasta
# ---------------------------------------------------------------------------
apagar_item_schema = {
    "type": "function",
    "function": {
        "name": "apagar_item",
        "description": "Apaga um arquivo ou pasta do computador. AÇÃO DESTRUTIVA — use apenas quando o usuário pedir explicitamente.",
        "parameters": {
            "type": "object",
            "properties": {
                "caminho": {"type": "string", "description": "Caminho completo do item a apagar."},
            },
            "required": ["caminho"],
        },
    },
}


def apagar_item(caminho: str) -> str:
    if not os.path.exists(caminho):
        return f"Nada para apagar: '{caminho}' não existe."

    tipo = "pasta" if os.path.isdir(caminho) else "arquivo"

    if not _confirmar(
        f"APAGAR {tipo}: {caminho}?",
        acao="apagar_item", caminho=caminho,
    ):
        return "Exclusão cancelada pelo usuário."

    try:
        if os.path.isdir(caminho):
            shutil.rmtree(caminho)
            return f"Pasta apagada: {caminho}"
        else:
            os.remove(caminho)
            return f"Arquivo apagado: {caminho}"
    except Exception as e:
        return f"Erro ao apagar: {e}"
