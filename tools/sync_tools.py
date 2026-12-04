"""
sync_tools.py — Ferramenta de sincronização de memória para a AILA.

Permite que a AILA execute a sincronização diretamente via tool,
sem precisar delegar a um agente ou rodar subprocess.
Importa as funções do sync_memoria.py e as expõe como tools.

IMPORTANTE: a tool SEMPRE retorna um resumo textual (string) do que
mudou — nunca um dict cru. Objetos Python não serializáveis no campo
'content' da tool result corrompem o histórico e travam a API da LLM.
"""

from tools.sync_memoria import sincronizar, regenerar_inventario

# ── Schema ─────────────────────────────────────────────────────────

sincronizar_memoria_schema = {
    "type": "function",
    "function": {
        "name": "sincronizar_memoria",
        "description": (
            "Sincroniza a memória da AILA: varre a pasta raiz, detecta "
            "arquivos novos, alterados ou removidos desde a última sincronização, "
            "gera um relatório Markdown e atualiza o inventário. "
            "Sempre retorna um resumo do que foi alterado. "
            "Use quando o Sr Luan pedir para 'atualizar' ou 'sincronizar'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "rebuild": {
                    "type": "boolean",
                    "description": (
                        "Se True, regenera o inventário do zero (ignora o anterior). "
                        "Útil quando o inventário está corrompido ou muito defasado. "
                        "Padrão: False."
                    ),
                },
            },
            "required": [],
        },
    },
}

# ── Formatação do resumo ───────────────────────────────────────────

def formatar_resumo(resultado: dict) -> str:
    """
    Transforma o dict de resultado do sync em um resumo legível em
    português, pronto para entrar no histórico como texto puro.
    """
    novos = resultado.get("novos", [])
    alterados = resultado.get("alterados", [])
    removidos = resultado.get("removidos", [])
    total = resultado.get("total", 0)
    relatorio = resultado.get("relatorio", "")

    linhas = [
        f"🔄 Sincronização concluída — {len(novos)} novos, "
        f"{len(alterados)} alterados, {len(removidos)} removidos "
        f"(total: {total} arquivos)."
    ]

    if novos:
        linhas.append("")
        linhas.append("🆕 **Novos:**")
        linhas.extend(f"- {r}" for r in novos[:20])
        if len(novos) > 20:
            linhas.append(f"- ...e mais {len(novos) - 20} arquivos.")

    if alterados:
        linhas.append("")
        linhas.append("✏️ **Alterados:**")
        linhas.extend(f"- {r}" for r in alterados[:20])
        if len(alterados) > 20:
            linhas.append(f"- ...e mais {len(alterados) - 20} arquivos.")

    if removidos:
        linhas.append("")
        linhas.append("🗑️ **Removidos:**")
        linhas.extend(f"- {r}" for r in removidos[:20])
        if len(removidos) > 20:
            linhas.append(f"- ...e mais {len(removidos) - 20} arquivos.")

    if not (novos or alterados or removidos):
        linhas.append("")
        linhas.append("Nenhuma alteração detectada desde a última sincronização.")

    if relatorio:
        linhas.append("")
        linhas.append(f"📄 Relatório completo: `{relatorio}`")

    return "\n".join(linhas)

# ── Função principal ───────────────────────────────────────────────

def sincronizar_memoria(rebuild: bool = False) -> str:
    """
    Executa a sincronização da memória e retorna SEMPRE uma string
    com o resumo do que foi alterado.

    Args:
        rebuild: Se True, regenera inventário do zero.

    Returns:
        str: Resumo textual do resultado da sincronização.
    """
    try:
        if rebuild:
            total = regenerar_inventario()
            return (
                f"🔄 Inventário regenerado do zero: {total} arquivos registrados. "
                "Nenhum diff foi gerado — a próxima sincronização fará a "
                "comparação normalmente."
            )
        resultado = sincronizar(verbose=False)
        return formatar_resumo(resultado)
    except Exception as e:
        return f"Erro ao sincronizar memória: {e}"
