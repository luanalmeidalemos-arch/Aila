"""
Registro central das tools da AILA.
Pra adicionar uma nova ferramenta:
  1. Escreva a função em um arquivo tools/<algo>_tools.py
  2. Importe aqui e adicione no TOOLS (schema) e no FUNCTIONS (execução real)
"""

from tools.leitura_tools import (
    listar_pasta, listar_pasta_schema,
    ler_arquivo_sistema, ler_arquivo_sistema_schema,
)
from tools.busca_tools import buscar_em_arquivos, buscar_em_arquivos_schema

from tools.criacao_tools import (
    criar_arquivo, criar_arquivo_schema,
    criar_pasta, criar_pasta_schema,
)
from tools.apagamento_tools import (
    apagar_item, apagar_item_schema,
)
from tools.editor_tools import (
    editar_arquivo, editar_arquivo_schema,
)
from core.autorizacao import AutorizacaoNecessaria
from tools.aprovacao_tools import (
    aprovar_tarefa, aprovar_tarefa_schema,
    finalizar_projeto_aprovado, finalizar_projeto_aprovado_schema,
)
from tools.hora_data import obter_hora_data, obter_hora_data_schema
from tools.web_tools import (
    buscar_web, buscar_web_schema,
    ler_pagina_web, ler_pagina_web_schema,
)
from tools.sync_tools import sincronizar_memoria, sincronizar_memoria_schema
from tools.documentos_tools import ler_documento, ler_documento_schema
from tools.planilha_tools import criar_planilha, criar_planilha_schema
from tools.monitor_tools import (
    desligar_monitores, desligar_monitores_schema,
    ligar_monitores, ligar_monitores_schema,
)
from tools.captura_design_tools import (
    capturar_design_site, capturar_design_site_schema,
    capturar_design_imagem, capturar_design_imagem_schema,
    listar_capturas, listar_capturas_schema,
    ler_captura, ler_captura_schema,
)
from core.args_utils import normalizar_argumentos
from core.log import get_logger

_log = get_logger("tools")
from agents.registry import delegar_para_agente, delegar_para_agente_schema

import threading
# Schemas no formato que a API da Groq/OpenAI espera (function calling)
#
# memory_tools.py foi REMOVIDO (13/09/2026, decisão do Sr Luan):
# salvar_pessoa/salvar_sobre_mim/salvar_projeto/salvar_curiosidade/
# registrar_conversa/buscar_memoria não existem mais. Criação dentro do
# cofre agora é sempre via MCP Obsidian (templates definidos em prompt).
# Busca: MCP primeiro; listar_pasta/ler_arquivo_sistema como fallback
# quando o MCP falhar — ver core/prompts/regras.md.
TOOLS = [
    listar_pasta_schema,
    ler_arquivo_sistema_schema,
    buscar_em_arquivos_schema,
    criar_arquivo_schema,
    criar_pasta_schema,
    editar_arquivo_schema,
    apagar_item_schema,
    aprovar_tarefa_schema,
    finalizar_projeto_aprovado_schema,
    delegar_para_agente_schema,
    obter_hora_data_schema,
    sincronizar_memoria_schema,
    buscar_web_schema,
    ler_pagina_web_schema,
    ler_documento_schema,
    criar_planilha_schema,
    desligar_monitores_schema,
    ligar_monitores_schema,
    capturar_design_site_schema,
    listar_capturas_schema,
    ler_captura_schema,
    capturar_design_imagem_schema,
]

# Mapeamento nome -> função Python real que será executada
FUNCTIONS = {
    "listar_pasta": listar_pasta,
    "ler_arquivo_sistema": ler_arquivo_sistema,
    "buscar_em_arquivos": buscar_em_arquivos,
    "criar_arquivo": criar_arquivo,
    "criar_pasta": criar_pasta,
    "editar_arquivo": editar_arquivo,
    "apagar_item": apagar_item,
    "aprovar_tarefa": aprovar_tarefa,
    "finalizar_projeto_aprovado": finalizar_projeto_aprovado,
    "delegar_para_agente": delegar_para_agente,
    "obter_hora_data": obter_hora_data,
    "sincronizar_memoria": sincronizar_memoria,
    "buscar_web": buscar_web,
    "ler_pagina_web": ler_pagina_web,
    "ler_documento": ler_documento,
    "criar_planilha": criar_planilha,
    "desligar_monitores": desligar_monitores,
    "ligar_monitores": ligar_monitores,
    "capturar_design_site": capturar_design_site,
    "listar_capturas": listar_capturas,
    "ler_captura": ler_captura,
    "capturar_design_imagem": capturar_design_imagem,
}

# ---------------------------------------------------------------------------
# Ferramentas MCP — carregadas sob demanda (lazy) com RETRY.
#
# Problema que esta versão resolve: antes, o carregamento tentava UMA única
# vez por processo. Se o servidor MCP (ex: Gmail) ainda estava subindo no
# momento da tentativa, a falha era silenciosa e a AILA "desistia pra
# sempre" — mesmo depois do servidor ficar de pé.
#
# Agora:
#   - Tenta até _MCP_MAX_TENTATIVAS vezes, com intervalo _MCP_RETRY_DELAY
#     entre tentativas (cobre a corrida contra o Docker no boot).
#   - Se esgotar as tentativas, libera a flag para que uma chamada futura
#     tente de novo (a ferramenta pode entrar "no meio da vida" da AILA).
#   - force=True ignora a flag e força recarga a qualquer momento.
# ---------------------------------------------------------------------------
_mcp_carregado = False
_mcp_lock = threading.Lock()
_mcp_tool_names = set()

_MCP_MAX_TENTATIVAS = 3
_MCP_RETRY_DELAY = 2.0

# Descricoes em portugues, com instrucao de uso, para as tools do grafo (Graphify).
# O servidor entrega descricoes genericas em ingles, e o LLM acabava preferindo a busca.
_DESCRICOES_GRAFO = {
    "mcp_grafo_get_node": (
        "Grafo do codigo: devolve onde uma funcao, classe ou arquivo esta definido "
        "(arquivo e linha). Use label=<nome>, ex.: _selecionar_tools."
    ),
    "mcp_grafo_get_neighbors": (
        "Grafo do codigo: lista QUEM CHAMA e O QUE CHAMA uma funcao, classe ou arquivo, "
        "cada um com arquivo:linha, em UMA chamada. Use para 'quem chama X', 'o que "
        "depende de X' e 'o que quebra se eu mudar X'. label=<nome>, ex.: _selecionar_tools. "
        "As linhas podem estar defasadas em alguns pontos: confirme com buscar_em_arquivos."
    ),
    "mcp_grafo_shortest_path": (
        "Grafo do codigo: menor caminho de chamadas ou imports entre duas funcoes ou "
        "arquivos (source e target). Use para 'como A chega em B'."
    ),
}

def _carregar_mcp_se_necessario(force=False):
    """
    Carrega ferramentas MCP com retry, garantindo:
    - Apenas uma inicialização por vez.
    - Nenhum schema MCP duplicado em TOOLS.
    - Atualização correta das ferramentas em caso de recarga.
    """
    global _mcp_carregado, _mcp_tool_names

    # O lock também protege a verificação da flag.
    # Uma segunda thread espera a primeira terminar.
    with _mcp_lock:

        if _mcp_carregado and not force:
            return

        for tentativa in range(1, _MCP_MAX_TENTATIVAS + 1):
            try:
                from functools import partial
                from tools.mcp_bridge import (
                    carregar_ferramentas_mcp,
                    chamar_ferramenta_mcp,
                )

                schemas = carregar_ferramentas_mcp()

                # Organiza por nome para eliminar duplicações
                # eventualmente devolvidas pelos servidores.
                schemas_por_nome = {}

                for schema in schemas:
                    tool_name = schema["function"]["name"]

                    if tool_name in _DESCRICOES_GRAFO:
                        schema["function"]["description"] = (
                            _DESCRICOES_GRAFO[tool_name]
                        )

                    schemas_por_nome[tool_name] = schema

                novos_nomes = set(schemas_por_nome)

                # Remove schemas MCP antigos e possíveis duplicatas.
                # Os schemas nativos da AILA são preservados.
                TOOLS[:] = [
                    schema
                    for schema in TOOLS
                    if schema.get("function", {}).get("name")
                    not in (_mcp_tool_names | novos_nomes)
                ]

                # Atualiza as funções registradas.
                for tool_name, schema in schemas_por_nome.items():
                    FUNCTIONS[tool_name] = partial(
                        chamar_ferramenta_mcp,
                        tool_name,
                    )

                # Remove funções MCP que deixaram de existir.
                for tool_name in _mcp_tool_names - novos_nomes:
                    FUNCTIONS.pop(tool_name, None)

                # Registra os schemas atualizados uma única vez.
                TOOLS.extend(schemas_por_nome.values())

                _mcp_tool_names = novos_nomes
                _mcp_carregado = True

                _log.debug(
                    "%d ferramentas MCP carregadas (tentativa %s)",
                    len(novos_nomes),
                    tentativa,
                )
                return

            except Exception as e:
                _log.warning(
                    "falha ao carregar ferramentas MCP "
                    "tentativa=%s/%s tipo=%s",
                    tentativa,
                    _MCP_MAX_TENTATIVAS,
                    type(e).__name__,
                )

                if tentativa < _MCP_MAX_TENTATIVAS:
                    import time
                    time.sleep(_MCP_RETRY_DELAY)

        # Se era a primeira carga, continua como não carregado.
        # Se era uma recarga forçada, preserva o registro anterior.
        _log.error(
            "Não foi possível carregar ferramentas MCP após %s tentativas.",
            _MCP_MAX_TENTATIVAS,
        )


def _converter_resultado_mcp(resultado):
    """
    Converte o CallToolResult do MCP em texto legível pela AILA.
    Preserva os nomes dos campos, como EXIT_CODE, STDOUT e STDERR.
    """

    # Não altera retornos que não sejam resultados MCP.
    if not hasattr(resultado, "content") or not hasattr(resultado, "isError"):
        return resultado

    partes = []

    if getattr(resultado, "isError", False):
        partes.append("ERRO INFORMADO PELO SERVIDOR MCP:")

    conteudo = getattr(resultado, "content", None) or []

    for bloco in conteudo:
        texto = getattr(bloco, "text", None)
        nome = getattr(bloco, "name", None)

        if texto is not None:
            if nome:
                partes.append(f"{nome}:\n{texto}")
            else:
                partes.append(texto)

    # Se não houver blocos de texto, tenta aproveitar o conteúdo estruturado.
    if not partes:
        estruturado = getattr(resultado, "structuredContent", None)

        if estruturado is None:
            estruturado = getattr(resultado, "structured_content", None)

        if estruturado is not None:
            import json
            return json.dumps(estruturado, ensure_ascii=False, default=str)

        return str(resultado)

    return "\n\n".join(partes)

        
def execute_tool(name: str, arguments: dict) -> str:
    """Executa a tool pelo nome e retorna o resultado como string.

    IMPORTANTE: AutorizacaoNecessaria é RE-LANÇADA (não capturada)
    para que o Agent possa capturar no step() e tratar via chat.
    """
    # Tenta carregar MCP se a tool não existe ainda
    if name not in FUNCTIONS:
        _carregar_mcp_se_necessario()

    if name not in FUNCTIONS:
        return f"Erro: ferramenta '{name}' não encontrada."
    try:
        arguments = normalizar_argumentos(arguments)
        if name in ("mcp_grafo_get_neighbors", "mcp_grafo_query_graph"):
            # Limita a resposta do grafo (o servidor devolve cada vez mais nos grandes).
            arguments = dict(arguments)
            try:
                orcamento = int(arguments.get("token_budget") or 600)
            except (TypeError, ValueError):
                orcamento = 600
            arguments["token_budget"] = max(200, min(orcamento, 1500))
            
        if name in ("mcp_obsidian_search_simple", "mcp_obsidian_search_query"):
            from config import (
                OBSIDIAN_BUSCA_CONTEXTO_CHARS,
                OBSIDIAN_BUSCA_MAX_ARQUIVOS,
            )
            arguments = dict(arguments)
            parametro_limite = _parametro_limite_resultados(name)
            if parametro_limite and parametro_limite not in arguments:
                arguments[parametro_limite] = OBSIDIAN_BUSCA_MAX_ARQUIVOS
            if name == "mcp_obsidian_search_simple":
                from tools.obsidian_result_utils import limitar_argumento_context_length
                arguments = limitar_argumento_context_length(
                    arguments, max_chars=OBSIDIAN_BUSCA_CONTEXTO_CHARS
                )

        resultado = FUNCTIONS[name](**arguments)
        if name in ("mcp_obsidian_search_simple", "mcp_obsidian_search_query"):
            from config import (
                OBSIDIAN_BUSCA_CONTEXTO_CHARS,
                OBSIDIAN_BUSCA_MAX_ARQUIVOS,
                OBSIDIAN_BUSCA_MAX_CHARS,
                OBSIDIAN_BUSCA_MAX_MATCHES_POR_ARQUIVO,
            )
            from tools.obsidian_result_utils import limitar_resultado_busca_obsidian
            return limitar_resultado_busca_obsidian(
                resultado,
                max_files=OBSIDIAN_BUSCA_MAX_ARQUIVOS,
                max_matches_per_file=OBSIDIAN_BUSCA_MAX_MATCHES_POR_ARQUIVO,
                context_chars=OBSIDIAN_BUSCA_CONTEXTO_CHARS,
                max_chars=OBSIDIAN_BUSCA_MAX_CHARS,
            )
        return _converter_resultado_mcp(resultado)
    except AutorizacaoNecessaria:
        raise  # deixa o Agent capturar e perguntar no chat
    except Exception as e:
        return f"Erro ao executar '{name}': {e}"


def _parametro_limite_resultados(tool_name: str):
    """Localiza no schema carregado um parâmetro que limite resultados."""
    schema = next(
        (t.get("function", {}) for t in TOOLS
         if t.get("function", {}).get("name") == tool_name),
        {},
    )
    properties = (schema.get("parameters") or {}).get("properties") or {}
    nomes_conhecidos = {
        "limit", "maxresults", "max_results", "resultlimit", "result_limit",
        "maxmatches", "max_matches", "numresults", "num_results", "pagesize",
    }
    for nome, definicao in properties.items():
        normalizado = nome.replace("-", "_").lower()
        descricao = str(definicao.get("description", "")).lower()
        nome_indica_limite = (
            normalizado in nomes_conhecidos
            or "limit" in normalizado
            or ("max" in normalizado and any(t in normalizado for t in ("result", "match", "item")))
        )
        descricao_indica_limite = (
            any(t in descricao for t in ("result", "match", "hit"))
            and any(t in descricao for t in ("limit", "maximum", "maximo", "number of", "quantidade"))
            and not any(t in descricao for t in ("character", "context", "per match", "por match"))
        )
        if nome_indica_limite or descricao_indica_limite:
            return nome
    return None

# Expõe a função de carregar MCP explicitamente pra quem quiser forçar
def carregar_mcp_agora(force=False):
    """Força carregamento das ferramentas MCP agora."""
    _carregar_mcp_se_necessario(force=force)

if __name__ == "__main__":
    import threading
    import time

    print("\n=== TESTE DE CONCORRÊNCIA MCP ===")

    resultados = []
    erros = []


# --- rotinas (Fase 1, 12/12/2026) -------------------------------------------
try:
    from tools.rotinas_tools import TOOLS as _TOOLS_ROTINAS, FUNCTIONS as _FUNCS_ROTINAS
    TOOLS.extend(_TOOLS_ROTINAS)
    FUNCTIONS.update(_FUNCS_ROTINAS)
except Exception as _e_rotinas:  # nunca derruba a AILA por causa das rotinas
    print(f"[rotinas] tools não registradas: {type(_e_rotinas).__name__}: {_e_rotinas}")
