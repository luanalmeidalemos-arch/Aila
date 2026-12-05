"""
Agente Revisor — conferência independente do que um desenvolvedor entregou.

Só LÊ e EXECUTA verificações (nunca cria/edita/apaga) — de propósito:
revisão independente perde valor se quem revisa também pode "corrigir por
baixo dos panos". Trabalha em cima do plano novo
(docs/planos/<slug>/plano.md) e do técnico do desenvolvedor
(tecnico_back.md ou tecnico_front.md, no projeto):

  1. Roda a suíte completa e compara com o que a tabela Progresso alega
     (divergência de evidência é achado, mesmo com o código certo).
  2. Confere cada "Pronto quando" do plano contra os testes e o código.
  3. Confere escopo e padrões (padroes_backend.md e padroes_frontend.md)
     com buscas dirigidas.

Retorna APROVADO, REPROVADO ou PARCIAL, com a lista específica de
problemas. Quem o chama é a AILA, que apresenta o resultado ao Sr Luan.
"""

from agents.base_agent import BaseAgent
from tools.leitura_tools import (
    listar_pasta, listar_pasta_schema,
    ler_arquivo_sistema, ler_arquivo_sistema_schema,
)
from tools.execucao_tools import executar_comando, executar_comando_schema

from tools.busca_tools import buscar_em_arquivos, buscar_em_arquivos_schema
from tools.grafo_tools import consultar_grafo, consultar_grafo_schema


class RevisorAgent(BaseAgent):
    nome = "revisor"
    prompt_file = "revisor.md"
    prompts_extra = ["comum.md", "padroes_backend.md", "padroes_frontend.md"]
    max_iteracoes = 45
    max_chamadas_ferramentas = 30
    max_tempo_segundos = 1200.0  # 20 min
    tools = [
        listar_pasta_schema,
        ler_arquivo_sistema_schema,
        executar_comando_schema,
        buscar_em_arquivos_schema,
        consultar_grafo_schema,
    ]
    tool_functions = {
        "listar_pasta": listar_pasta,
        "ler_arquivo_sistema": ler_arquivo_sistema,
        "executar_comando": executar_comando,
        "buscar_em_arquivos": buscar_em_arquivos,
        "consultar_grafo": consultar_grafo,
    }
