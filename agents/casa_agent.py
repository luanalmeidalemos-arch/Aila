"""
Agente de casa — controla aparelhos smart via Home Assistant. Genérico:
qualquer aparelho integrado no HA (ar condicionado, luz, tomada) já
funciona aqui, sem precisar de tool nova por tipo de dispositivo.
"""

from agents.base_agent import BaseAgent
from tools.casa_tools import (
    listar_dispositivos_casa, listar_dispositivos_casa_schema,
    controlar_dispositivo_casa, controlar_dispositivo_casa_schema,
)

class CasaAgent(BaseAgent):
    nome = "casa"
    prompt_file = "casa.md"
    tools = [listar_dispositivos_casa_schema, controlar_dispositivo_casa_schema]
    tool_functions = {
        "listar_dispositivos_casa": listar_dispositivos_casa,
        "controlar_dispositivo_casa": controlar_dispositivo_casa,
    }
