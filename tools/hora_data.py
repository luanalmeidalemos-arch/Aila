"""
hora_data.py — Tool da AILA para obter a hora e data atual.
Segue o mesmo padrão das outras tools (schema + função real).
"""

from datetime import datetime


obter_hora_data_schema = {
    "type": "function",
    "function": {
        "name": "obter_hora_data",
        "description": (
            "Retorna a data e hora atuais do sistema no formato dd/mm/aaaa hh:mm:ss. "
            "Use quando o usuário perguntar que horas são, qual a data de hoje, "
            "ou quando precisar saber o horário atual."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
}


def obter_hora_data() -> str:
    """Retorna a data e hora atuais formatadas."""
    agora = datetime.now()
    return f"Data e hora atual: {agora.strftime('%d/%m/%Y %H:%M:%S')}"


if __name__ == "__main__":
    print(obter_hora_data())
