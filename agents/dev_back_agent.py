"""
Agente Dev Back-end — constrói a parte de servidor do que o Planejador
definiu (API, regras de negócio, dados).

Lê o plano (docs/planos/<slug>/plano.md) e os contextos que as etapas dele
indicam. Trabalha em duas fases:
  1. Planejamento técnico: valida o plano e grava tecnico_back.md no
     projeto (stack, estrutura, dados, rotas, segurança, erros, testes).
     Não escreve código. Para e espera a aprovação do Sr Luan.
  2. Implementação: etapa por etapa, com testes, seguindo o tecnico_back.md
     aprovado.

Os padrões (stack, estrutura, segurança, erros, testes) ficam em
agents/prompts/padroes_backend.md, carregado como prompt extra, para
poderem ser editados sem mexer no prompt principal.

A AILA chama o dev_back direto via delegar_para_agente, um passo por vez,
parando a cada etapa para o Sr Luan decidir.
"""

from agents.base_agent import BaseAgent
from tools.leitura_tools import (
    listar_pasta, listar_pasta_schema,
    ler_arquivo_sistema, ler_arquivo_sistema_schema,
)
from tools.criacao_tools import (
    criar_arquivo, criar_arquivo_schema,
    criar_pasta, criar_pasta_schema,
)
from tools.editor_tools import editar_arquivo, editar_arquivo_schema
from tools.execucao_tools import executar_comando, executar_comando_schema
from tools.busca_tools import buscar_em_arquivos, buscar_em_arquivos_schema
from tools.grafo_tools import consultar_grafo, consultar_grafo_schema


class DevBackAgent(BaseAgent):
    nome = "dev_back"
    prompt_file = "dev_back.md"
    prompts_extra = ["comum.md", "padroes_backend.md"]
    max_iteracoes = 60
    max_tempo_segundos = 1800.0  # 30 min — construir + testar pode levar tempo
    tools = [
        listar_pasta_schema,
        ler_arquivo_sistema_schema,
        criar_arquivo_schema,
        criar_pasta_schema,
        editar_arquivo_schema,
        executar_comando_schema,
        buscar_em_arquivos_schema,
        consultar_grafo_schema,
    ]
    tool_functions = {
        "listar_pasta": listar_pasta,
        "ler_arquivo_sistema": ler_arquivo_sistema,
        "criar_arquivo": criar_arquivo,
        "criar_pasta": criar_pasta,
        "editar_arquivo": editar_arquivo,
        "executar_comando": executar_comando,
        "buscar_em_arquivos": buscar_em_arquivos,
        "consultar_grafo": consultar_grafo,
    }
