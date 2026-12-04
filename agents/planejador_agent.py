"""
Agente Planejador — primeiro passo de qualquer projeto/plano novo.

Conversa com o Sr Luan (turno a turno, via chamadas separadas da AILA)
pra fechar arquitetura, arquivos e ordem de execução ANTES de qualquer
código ser escrito. Dá opiniões reais de desenvolvedor: caminhos
melhores, trade-offs, riscos — não só um checklist.

Estado persiste em ARQUIVO (docs/planos/<slug>.md), não em memória de
sessão — cada chamada nova relê o arquivo existente (se houver) e
atualiza, em vez de recomeçar do zero. Isso permite revisão ao longo de
várias mensagens do usuário sem repetir o plano inteiro em texto a cada
vez (caro em token, arriscado de truncar).

Fecha o plano e devolve o resultado em texto. NÃO tem aprovar_tarefa
nas tools: confirmação manual é pedido da AILA principal, nunca de
sub-agente — quem chama aprovar_tarefa é ela, depois do sinal de
concordância dele na conversa. No fim, devolve o resumo e o
caminho do plano em docs/planos/<slug>.md (sem assumir aprovação).

Antes de fechar o plano (Status: PRONTO PARA APROVAÇÃO), roda
`python tools/validar_plano.py docs/planos/<slug>` via executar_comando
e corrige o que voltar como ERRO. O validador só confere ESTRUTURA do
plano (tópicos, etapas, caminhos, design.md) — não escreve nem corrige
nada por conta própria.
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
# executar_comando entra SÓ para rodar tools/validar_plano.py no próprio
# plano antes de fechar (ver "Fase B" no prompt). Não é para construir nada.
from tools.execucao_tools import executar_comando, executar_comando_schema
# aprovar_tarefa NÃO entra aqui: sub-agente não pede confirmação manual
# (ver core/autorizacao.py — a aprovação é feita pela AILA principal)

from tools.busca_tools import buscar_em_arquivos, buscar_em_arquivos_schema
from tools.grafo_tools import consultar_grafo, consultar_grafo_schema

class PlanejadorAgent(BaseAgent):
    nome = "planejador"
    prompt_file = "planejador.md"
    max_iteracoes = 30
    max_tempo_segundos = 400.0  # ~6-7 minutos — conversa/raciocínio, não execução pesada
    tools = [
        listar_pasta_schema,
        ler_arquivo_sistema_schema,
        criar_arquivo_schema,
        criar_pasta_schema,
        editar_arquivo_schema,
        executar_comando_schema,
        # aprovar_tarefa_schema: fora de propósito (aprovação é da AILA)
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
        # "aprovar_tarefa": removida — aprovacao e feita pela AILA principal
        "buscar_em_arquivos": buscar_em_arquivos,
        "consultar_grafo": consultar_grafo,
    }