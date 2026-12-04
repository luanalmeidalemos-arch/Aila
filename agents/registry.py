"""
Registro de sub-agentes disponíveis + a tool genérica que a AILA principal
usa pra delegar uma tarefa a um deles.

Pra adicionar um agente novo:
  1. Crie agents/<nome>_agent.py com uma classe herdando de BaseAgent
  2. Registre aqui em AGENTES
Pronto — a AILA já pode chamá-lo via delegar_para_agente, sem precisar
de uma tool nova pra cada agente.

Equipe de desenvolvimento (13/09/2026):
  planejador     → elabora/negocia o plano com o Sr Luan e devolve o
                   resumo + caminho em docs/planos/. NÃO aprova nada:
                   quem chama aprovar_tarefa() é a AILA principal.
  dev_back       → back-end de um plano já fechado: valida o plano, grava o
                   tecnico_back.md e depois implementa com testes. Chamado
                   direto pela AILA, um passo por vez.
  dev_front      → tela (HTML/CSS/JS) de um plano já fechado, depois que o
                   back-end das etapas que ela consome está concluído: grava o
                   tecnico_front.md e depois implementa em static/. Chamado direto.
  revisor        → auditoria independente (idem).
"""

from agents.casa_agent import CasaAgent
from agents.capacidades_agent import CapacidadesAgent
from agents.planejador_agent import PlanejadorAgent
from agents.dev_back_agent import DevBackAgent
from agents.dev_front_agent import DevFrontAgent
from agents.revisor_agent import RevisorAgent
import time
from core.log import get_logger, preview
AGENTES = {
    "casa": CasaAgent,
    "capacidades": CapacidadesAgent,
    "planejador": PlanejadorAgent,
    "dev_back": DevBackAgent,
    "dev_front": DevFrontAgent,
    "revisor": RevisorAgent,
}
logger = get_logger("agents")

delegar_para_agente_schema = {
    "type": "function",
    "function": {
        "name": "delegar_para_agente",
        "description": (
            "Delega uma tarefa a um agente especializado. Use 'planejador' "
            "quando o Sr Luan pedir um projeto/plano novo (site, sistema, "
            "script, feature) — ele elabora a proposta, dá conselhos reais "
            "de desenvolvedor, itera com o Sr Luan até fechar o plano. "
            "Ele NÃO aprova nada: aprovar_tarefa é sempre da AILA, com o "
            "sim do Sr Luan. Depois disso use 'dev_back' só quando "
            "o Sr Luan pedir explicitamente o back-end de um plano já fechado "
            "(ele valida o plano e grava o técnico antes de codar). "
            "Use 'dev_front' só quando o Sr Luan pedir explicitamente a tela "
            "de um plano já fechado cujo back-end já foi feito. "
            "Use 'casa' pra Home "
            "Assistant e 'capacidades' pra consultar o que a AILA sabe "
            "fazer agora. NÃO use para leitura/criação/edição/apagamento "
            "simples de arquivo — isso a própria AILA faz direto com "
            "listar_pasta/ler_arquivo_sistema/criar_arquivo/criar_pasta/"
            "editar_arquivo/apagar_item, sem delegar."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "agente": {
                    "type": "string",
                    "description": f"Nome do agente a usar. Opções: {', '.join(AGENTES.keys())}.",
                    "enum": list(AGENTES.keys()),
                },
                "tarefa": {
                    "type": "string",
                    "description": "Descrição clara da tarefa que o agente deve executar.",
                },
            },
            "required": ["agente", "tarefa"],
        },
    },
}


def delegar_para_agente(agente: str, tarefa: str) -> str:
    tarefa = (tarefa or "").strip()
    if not tarefa:
        return "Sem tarefa clara para delegar."

    texto = tarefa.lower()
    if texto in {"oi", "olá", "ola", "bom dia", "boa tarde", "boa noite", "tudo bem", "tudo bom", "opa", "salve"}:
        return "Mensagem de saudação sem tarefa específica; não foi necessário delegar."

    classe = AGENTES.get(agente)
    if not classe:
        return f"Agente '{agente}' não encontrado. Disponíveis: {', '.join(AGENTES.keys())}."

    inicio = time.monotonic()
    logger.info(
        "[DELEGACAO] início agente=%s tarefa=%s",
        agente, preview(tarefa, 200),
    )

    try:
        instancia = classe()
        resultado = instancia.executar(tarefa)
        return resultado
    except Exception:
        logger.exception("[DELEGACAO] erro agente=%s", agente)
        raise
    finally:
        duracao = (time.monotonic() - inicio) * 1000
        logger.info(
            "[DELEGACAO] fim agente=%s duracao=%.1fms",
            agente, duracao,
        )