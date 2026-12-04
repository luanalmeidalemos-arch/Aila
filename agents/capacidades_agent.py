"""
Agente especializado em mapear as CAPACIDADES atuais da AILA — quais
tools, agentes, skills e MCPs estão disponíveis agora. Gera/atualiza
docs/CAPACIDADES_ATUAIS.md.

Diferente do IndexadorAgent (removido): este agente não indexa "onde
fica o conteúdo de cada arquivo" — ele documenta "o que a AILA sabe
fazer".
"""

from agents.base_agent import BaseAgent
from tools.leitura_tools import (
    listar_pasta, listar_pasta_schema,
    ler_arquivo_sistema, ler_arquivo_sistema_schema,
)
from tools.criacao_tools import (
    criar_arquivo, criar_arquivo_schema,
)
from tools.capacidades_tools import listar_mcps_ativos, listar_mcps_ativos_schema


class CapacidadesAgent(BaseAgent):
    nome = "capacidades"
    prompt_file = "capacidades.md"
    max_iteracoes = 20
    max_tempo_segundos = 300.0  # 5 minutos
    tools = [
        listar_pasta_schema,
        ler_arquivo_sistema_schema,
        criar_arquivo_schema,
        listar_mcps_ativos_schema,
    ]
    tool_functions = {
        "listar_pasta": listar_pasta,
        "ler_arquivo_sistema": ler_arquivo_sistema,
        "criar_arquivo": criar_arquivo,
        "listar_mcps_ativos": listar_mcps_ativos,
    }