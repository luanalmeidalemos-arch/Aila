"""
Tools de controle de aparelhos de casa via API do Home Assistant.

Genérico por design: funciona com qualquer aparelho integrado no HA
(ar condicionado, luz, tomada, etc), não só um tipo específico —
qualquer coisa que você integrar no HA no futuro já funciona aqui
sem precisar de tool nova.

Capacidades suportadas:
- listar_dispositivos_casa: lista os aparelhos e seu estado atual
  (inclusive modo do clima e temperatura, quando disponível)
- controlar_dispositivo_casa:
  - ligar / desligar (switch, climate, light, fan)
  - definir_temperatura (climate)
  - definir_modo (climate) — ex: frio (cool), desumidificar (dry), etc
  - definir_velocidade_ventilador (climate) — ex: auto, baixa, média, alta
"""

import requests

from config import HA_URL, HA_TOKEN

# Modos padrão do Home Assistant para climate (HVAC modes)
MODOS_HVAC = {
    "off": "desligado",
    "heat": "aquecer",
    "cool": "frio",
    "dry": "secar",
    "fan_only": "ventilar",
    "auto": "automático",
}

# Tradução inversa: termo do usuário -> modo HVAC
TRADUCAO_MODOS = {
    "off": "off",
    "desligado": "off",
    "heat": "heat",
    "aquecer": "heat",
    "aquecimento": "heat",
    "quente": "heat",
    "cool": "cool",
    "frio": "cool",
    "friozinho": "cool",
    "gelado": "cool",
    "refrigerar": "cool",
    "resfriar": "cool",
    "ar": "cool",
    "ar condicionado": "cool",
    "dry": "dry",
    "secar": "dry",
    "seco": "dry",
    "desumidificar": "dry",
    "desumidificacao": "dry",
    "desumidificação": "dry",
    "ventilar": "fan_only",
    "ventilador": "fan_only",
    "ventilacao": "fan_only",
    "ventilação": "fan_only",
    "fan": "fan_only",
    "fan_only": "fan_only",
    "only fan": "fan_only",
    "só ventilador": "fan_only",
    "so ventilador": "fan_only",
    "auto": "auto",
    "automático": "auto",
    "automatico": "auto",
}

# Tradução de velocidade do ventilador (varia por fabricante, usamos o
# padrão mais comum do HA: low / medium / high / auto)
TRADUCAO_FAN = {
    "auto": "auto",
    "automático": "auto",
    "automatico": "auto",
    "baixa": "low",
    "baixo": "low",
    "low": "low",
    "média": "medium",
    "media": "medium",
    "médio": "medium",
    "medio": "medium",
    "medium": "medium",
    "alta": "high",
    "alto": "high",
    "high": "high",
    "max": "high",
    "máximo": "high",
    "maximo": "high",
}


def _check_config() -> str:
    if not HA_TOKEN:
        return "Erro: HA_TOKEN não configurado no .env."
    return ""


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {HA_TOKEN}",
        "Content-Type": "application/json",
    }


def _estado_climate(e: dict) -> str:
    """Monta uma descrição legível do estado de uma entidade climate."""
    attrs = e.get("attributes", {})
    estado = e.get("state", "desconhecido")
    hvac = attrs.get("hvac_action") or attrs.get("hvac_mode")
    temp = attrs.get("temperature")
    alvo = attrs.get("temperature_target") or attrs.get("target_temp")
    fan = attrs.get("fan_mode")

    partes = [f"estado={estado}"]
    if hvac:
        hvac_nome = MODOS_HVAC.get(hvac, hvac)
        partes.append(f"modo={hvac_nome}")
    if temp is not None:
        partes.append(f"temp_atual={temp}°C")
    if alvo is not None:
        partes.append(f"alvo={alvo}°C")
    if fan:
        partes.append(f"ventilador={fan}")
    return ", ".join(partes)


# ---------------------------------------------------------------------------
# listar_dispositivos_casa
# ---------------------------------------------------------------------------

listar_dispositivos_casa_schema = {
    "type": "function",
    "function": {
        "name": "listar_dispositivos_casa",
        "description": (
            "Lista os aparelhos de casa conectados ao Home Assistant e "
            "seu estado atual (ligado/desligado, modo, temperatura, etc)."
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}


def listar_dispositivos_casa() -> str:
    err = _check_config()
    if err:
        return err

    try:
        resp = requests.get(f"{HA_URL}/api/states", headers=_headers(), timeout=10)
        resp.raise_for_status()
        entidades = resp.json()

        # Só mostra os domínios controláveis relevantes, ignora sensores
        # de diagnóstico e afins pra não poluir a resposta.
        dominios_relevantes = ("climate", "switch", "light", "fan")
        relevantes = [e for e in entidades if e["entity_id"].split(".")[0] in dominios_relevantes]

        if not relevantes:
            return "Nenhum dispositivo controlável encontrado no Home Assistant."

        linhas = []
        for e in relevantes:
            nome = e.get("attributes", {}).get("friendly_name", e["entity_id"])
            dominio = e["entity_id"].split(".")[0]
            if dominio == "climate":
                linhas.append(f"- {nome} ({e['entity_id']}): {_estado_climate(e)}")
            else:
                estado = e.get("state", "desconhecido")
                linhas.append(f"- {nome} ({e['entity_id']}): {estado}")
        return "Dispositivos encontrados:\n" + "\n".join(linhas)
    except requests.exceptions.RequestException as e:
        return f"Erro ao conectar no Home Assistant: {e}"


# ---------------------------------------------------------------------------
# controlar_dispositivo_casa
# ---------------------------------------------------------------------------

controlar_dispositivo_casa_schema = {
    "type": "function",
    "function": {
        "name": "controlar_dispositivo_casa",
        "description": (
            "Liga, desliga ou ajusta um aparelho de casa integrado ao "
            "Home Assistant (ar condicionado, luz, tomada, etc). Use "
            "listar_dispositivos_casa primeiro se não souber o entity_id.\n\n"
            "Ações disponíveis:\n"
            "- ligar / desligar: qualquer aparelho (switch, climate, light, fan)\n"
            "- definir_temperatura: ar condicionado (climate) — passe 'temperatura' em °C\n"
            "- definir_modo: ar condicionado (climate) — passe 'modo' com um destes:\n"
            "    cool/frio (refrigerar), dry/secar/seco/desumidificar, heat/aquecer,\n"
            "    fan_only/ventilar/ventilador (só ventilador), auto (automático), off (desligado)\n"
            "- definir_velocidade_ventilador: ar condicionado (climate) — passe\n"
            "    'velocidade' com um destes: auto, low/baixa, medium/média, high/alta"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "entity_id": {
                    "type": "string",
                    "description": "ID do dispositivo, ex: 'climate.quarto_ar'.",
                },
                "acao": {
                    "type": "string",
                    "enum": [
                        "ligar",
                        "desligar",
                        "definir_temperatura",
                        "definir_modo",
                        "definir_velocidade_ventilador",
                    ],
                    "description": "Ação a executar.",
                },
                "temperatura": {
                    "type": "number",
                    "description": "Temperatura em °C — só usado se acao=definir_temperatura.",
                },
                "modo": {
                    "type": "string",
                    "description": (
                        "Modo do ar condicionado — só usado se acao=definir_modo. "
                        "Valores: cool/frio, dry/secar/seco/desumidificar, heat/aquecer, fan_only/ventilar/ventilador, auto, off."
                    ),
                },
                "velocidade": {
                    "type": "string",
                    "description": (
                        "Velocidade do ventilador — só usado se acao=definir_velocidade_ventilador. "
                        "Valores: auto, low/baixa, medium/média, high/alta."
                    ),
                },
            },
            "required": ["entity_id", "acao"],
        },
    },
}


def controlar_dispositivo_casa(
    entity_id: str,
    acao: str,
    temperatura: float = None,
    modo: str = None,
    velocidade: str = None,
) -> str:
    err = _check_config()
    if err:
        return err

    dominio = entity_id.split(".")[0]

    try:
        # --- ligar / desligar -------------------------------------------
        if acao in ("ligar", "desligar"):
            servico = f"{dominio}/turn_on" if acao == "ligar" else f"{dominio}/turn_off"
            payload = {"entity_id": entity_id}
            descricao = acao

        # --- definir temperatura ----------------------------------------
        elif acao == "definir_temperatura":
            if temperatura is None:
                return "Erro: informe a temperatura desejada (parâmetro 'temperatura')."
            if dominio != "climate":
                return f"Erro: definir_temperatura só se aplica a dispositivos climate, não '{dominio}'."
            servico = "climate/set_temperature"
            payload = {"entity_id": entity_id, "temperature": temperatura}
            descricao = f"definir temperatura para {temperatura}°C"

        # --- definir modo ------------------------------------------------
        elif acao == "definir_modo":
            if not modo:
                return "Erro: informe o modo desejado (parâmetro 'modo')."
            if dominio != "climate":
                return f"Erro: definir_modo só se aplica a dispositivos climate, não '{dominio}'."
            hvac = TRADUCAO_MODOS.get(str(modo).strip().lower())
            if not hvac:
                return (
                    f"Erro: modo '{modo}' não reconhecido. Use um destes: "
                    "frio (cool), secar/seco/desumidificar (dry), aquecer (heat), "
                    "ventilar/ventilador (fan_only), auto, off."
                )
            servico = "climate/set_hvac_mode"
            payload = {"entity_id": entity_id, "hvac_mode": hvac}
            descricao = f"definir modo para {MODOS_HVAC.get(hvac, hvac)}"

        # --- definir velocidade do ventilador -----------------------------
        elif acao == "definir_velocidade_ventilador":
            if not velocidade:
                return "Erro: informe a velocidade desejada (parâmetro 'velocidade')."
            if dominio != "climate":
                return f"Erro: definir_velocidade_ventilador só se aplica a dispositivos climate, não '{dominio}'."
            fan = TRADUCAO_FAN.get(str(velocidade).strip().lower())
            if not fan:
                return (
                    f"Erro: velocidade '{velocidade}' não reconhecida. Use: "
                    "auto, baixa (low), média (medium), alta (high)."
                )
            servico = "climate/set_fan_mode"
            payload = {"entity_id": entity_id, "fan_mode": fan}
            descricao = f"definir ventilador para {fan}"

        else:
            return f"Ação desconhecida: {acao}"

        resp = requests.post(
            f"{HA_URL}/api/services/{servico}",
            headers=_headers(),
            json=payload,
            timeout=10,
        )
        resp.raise_for_status()
        return f"Comando executado: {descricao} em {entity_id}"
    except requests.exceptions.RequestException as e:
        return f"Erro ao controlar o dispositivo: {e}"
