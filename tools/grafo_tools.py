"""
tools/grafo_tools.py — Consulta ao grafo do codigo (Graphify) para os agentes.

Os agentes (planejador, desenvolvedor, revisor) declaram suas tools como schemas
fixos (BaseAgent.tools) e nao enxergam as tools MCP. Esta tool e um wrapper
unico que chama o servidor `grafo` da ponte MCP. Somente leitura.
"""

LIMITE_TOKENS_GRAFO = 600

consultar_grafo_schema = {
    "type": "function",
    "function": {
        "name": "consultar_grafo",
        "description": (
            "Grafo do codigo: para uma funcao, classe ou arquivo, mostra onde esta definido "
            "(modo 'definicao') ou QUEM CHAMA e O QUE CHAMA, cada um com arquivo:linha "
            "(modo 'vizinhos', o padrao). Use antes de editar, para saber o impacto de mudar "
            "algo. nome = ex.: _selecionar_tools. As linhas podem estar defasadas: confirme "
            "com buscar_em_arquivos."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "nome": {"type": "string", "description": "Nome da funcao, classe ou arquivo."},
                "modo": {
                    "type": "string",
                    "enum": ["vizinhos", "definicao"],
                    "description": "'vizinhos' (padrao): quem chama e o que chama. 'definicao': onde esta definido.",
                },
            },
            "required": ["nome"],
        },
    },
}


def consultar_grafo(nome: str, modo: str = "vizinhos") -> str:
    nome = (nome or "").strip()
    if not nome:
        return "Informe o nome da funcao, classe ou arquivo."
    modo = str(modo or "vizinhos").lower()
    try:
        from tools.mcp_bridge import chamar_ferramenta_mcp

        if modo.startswith("def"):
            resultado = chamar_ferramenta_mcp("mcp_grafo_get_node", label=nome)
        else:
            resultado = chamar_ferramenta_mcp(
                "mcp_grafo_get_neighbors", label=nome, token_budget=LIMITE_TOKENS_GRAFO
            )
    except Exception as erro:
        return f"Grafo indisponivel ({type(erro).__name__}). Use buscar_em_arquivos."

    partes = getattr(resultado, "content", None)
    if partes is not None:
        texto = "".join(getattr(p, "text", "") or "" for p in partes)
    else:
        texto = str(resultado)
    return texto.strip() or f"Nada encontrado no grafo para '{nome}'."