"""
Agente Dev Front-end — constrói a tela (HTML, CSS e JS) do que o
Planejador definiu, consumindo a API que o dev_back já entregou.

Lê o plano (docs/planos/<slug>/plano.md), o design.md e a seção de rotas
do tecnico_back.md do projeto. Trabalha em duas fases:
  1. Planejamento técnico: valida o plano, confere que o back-end das
     etapas que a tela consome está concluído e grava tecnico_front.md no
     projeto. Não escreve código. Para e espera a aprovação do Sr Luan.
  2. Implementação: etapa por etapa, em static/, com testes automáticos
     de fumaça e um roteiro de conferência manual para o Sr Luan.

Os padrões (stack, estados da tela, erros, segurança, acessibilidade)
ficam em agents/prompts/padroes_frontend.md, carregado como prompt extra.

Nunca altera arquivos do back-end: se a tela precisar de algo que a API
não oferece, o dev_front para e reporta.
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


class DevFrontAgent(BaseAgent):
    nome = "dev_front"
    prompt_file = "dev_front.md"
    prompts_extra = ["comum.md", "padroes_frontend.md"]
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
    ]
    tool_functions = {
        "listar_pasta": listar_pasta,
        "ler_arquivo_sistema": ler_arquivo_sistema,
        "criar_arquivo": criar_arquivo,
        "criar_pasta": criar_pasta,
        "editar_arquivo": editar_arquivo,
        "executar_comando": executar_comando,
        "buscar_em_arquivos": buscar_em_arquivos,
    }
