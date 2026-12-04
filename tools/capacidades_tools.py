"""
tools/capacidades_tools.py — Introspecção das capacidades ativas da AILA.

Permite que um agente (ex: CapacidadesAgent) consulte, em tempo real,
quais ferramentas MCP estão carregadas — sem precisar adivinhar isso
lendo arquivo (MCPs não são arquivos .py locais, são carregados em
runtime via tools/registry.py:_carregar_mcp_se_necessario).
"""

listar_mcps_ativos_schema = {
    "type": "function",
    "function": {
        "name": "listar_mcps_ativos",
        "description": (
            "Lista as ferramentas MCP (integrações externas, ex: Gmail, "
            "GitHub, Figma) que estão atualmente carregadas e ativas na "
            "AILA. Use isso para saber quais MCPs existem de verdade, em "
            "vez de tentar descobrir via listar_pasta/ler_arquivo_sistema."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
}


def listar_mcps_ativos() -> dict:
    """
    Retorna a lista de tools MCP atualmente carregadas em tools/registry.py.

    Identifica MCPs pela diferença entre o conjunto de tools "nativas"
    (definidas nos módulos internos de tools/) e o que está em TOOLS
    no momento da chamada — qualquer coisa a mais veio de carregamento
    MCP (tools/registry.py:_carregar_mcp_se_necessario).
    """
    try:
        from tools.registry import TOOLS, carregar_mcp_agora

        # Garante que a tentativa de carregar MCP já rodou nesta sessão
        carregar_mcp_agora()

        nomes_core = {
            "salvar_pessoa", "salvar_sobre_mim", "salvar_projeto",
            "salvar_curiosidade", "registrar_conversa", "buscar_memoria",
            "listar_pasta", "ler_arquivo_sistema",
            "criar_arquivo", "criar_pasta",
            "apagar_item", "atualizar_prompt", "aprovar_tarefa",
            "finalizar_projeto_aprovado", "delegar_para_agente",
            "obter_hora_data", "sincronizar_memoria", "listar_mcps_ativos",
            "editar_arquivo",
        }

        mcps = [
            schema["function"]["name"]
            for schema in TOOLS
            if schema.get("function", {}).get("name") not in nomes_core
        ]

        if not mcps:
            return {"mcps_ativos": [], "total": 0, "obs": "Nenhum MCP carregado no momento."}

        return {"mcps_ativos": mcps, "total": len(mcps)}
    except Exception as e:
        return {"erro": f"Falha ao consultar MCPs ativos: {e}"}