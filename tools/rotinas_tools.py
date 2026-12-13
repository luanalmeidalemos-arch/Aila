"""
Tools de rotinas/avisos agendados da AILA.

A LLM só PREENCHE PARÂMETROS; quem calcula horários é o core/agendador.py.
As regras de uso (o que antes seria uma "skill") ficam na DESCRIÇÃO da tool:
elas só gastam tokens nos turnos em que o seletor libera estas tools.

Exporta:
  TOOLS     -> lista de schemas no formato function-calling
  FUNCTIONS -> {nome: função(**argumentos)}
"""
from core import agendador
from core.agendador import ErroRotina, descrever, descrever_intervalo, fmt_quando, proximos_horarios

NOMES_ROTINAS = (
    "agendar_rotina", "listar_rotinas", "cancelar_rotina",
    "pausar_rotina", "adiar_aviso", "confirmar_aviso",
)


def agendar_rotina(motivo, proximo, intervalo_horas=None, intervalo_minutos=None,
                   ate=None, confirmacao="feito", reaviso_minutos=10, max_reavisos=5):
    try:
        intervalo = None
        if intervalo_horas:
            intervalo = int(round(float(intervalo_horas) * 60))
        if intervalo_minutos:
            intervalo = int(intervalo_minutos)
        r = agendador.agendar(
            motivo, proximo, intervalo, ate, confirmacao,
            int(reaviso_minutos if reaviso_minutos is not None else 10),
            int(max_reavisos if max_reavisos is not None else 5),
        )
    except (ErroRotina, ValueError, TypeError) as e:
        return f"ERRO: {e}"
    horarios = ", ".join(fmt_quando(t) for t in proximos_horarios(r, 3))
    if not r["intervalo_min"]:
        fim = "É um aviso único"
    elif r["ate"]:
        fim = f"Vale até {fmt_quando(agendador._dt(r['ate']))}"
    else:
        fim = "Vale até o Sr Luan mandar parar"
    conf = {
        "feito": f"espera ele dizer que fez; se não responder, avisa de novo a cada {r['reaviso_min']} min (até {r['max_reavisos']}x)",
        "ouvi": f"espera um 'ok'; reavisa a cada {r['reaviso_min']} min (até {r['max_reavisos']}x)",
        "nenhuma": "só avisa, não espera resposta",
    }[r["confirmacao"]]
    return (
        f"OK. Rotina {r['id']} criada: «{r['motivo']}». "
        f"Próximos avisos: {horarios} ({descrever_intervalo(r['intervalo_min'])}). "
        f"{fim}. Confirmação: {conf}. "
        "Repita isso ao Sr Luan em uma frase curta, com os horários acima."
    )


def listar_rotinas():
    rotinas = agendador.listar()
    if not rotinas:
        return "Nenhuma rotina ativa ou pausada."
    return "\n".join(descrever(r) for r in rotinas)


def cancelar_rotina(rotina=None):
    try:
        r = agendador.cancelar(rotina)
    except ErroRotina as e:
        return f"ERRO: {e}"
    return f"OK. Rotina {r['id']} («{r['motivo']}») cancelada. Não vou mais avisar."


def pausar_rotina(rotina=None, pausar=True):
    try:
        r = agendador.pausar(rotina, bool(pausar))
    except ErroRotina as e:
        return f"ERRO: {e}"
    if r["estado"] == "pausada":
        return f"OK. Rotina {r['id']} («{r['motivo']}») pausada."
    return (f"OK. Rotina {r['id']} («{r['motivo']}») retomada. "
            f"Próximo aviso {fmt_quando(agendador._dt(r['proximo']))}.")


def adiar_aviso(rotina=None, minutos=10):
    try:
        r = agendador.adiar(rotina, minutos)
    except ErroRotina as e:
        return f"ERRO: {e}"
    return f"OK. Vou avisar de novo sobre «{r['motivo']}» em {int(minutos)} minutos."


def confirmar_aviso(rotina=None):
    try:
        r = agendador.confirmar(rotina)
    except ErroRotina as e:
        return f"ERRO: {e}"
    if r["estado"] == "ativa":
        return (f"OK. «{r['motivo']}» confirmado. "
                f"Próximo aviso {fmt_quando(agendador._dt(r['proximo']))}.")
    return f"OK. «{r['motivo']}» confirmado. A rotina terminou."


_DESC_AGENDAR = (
    "Cria um aviso que a AILA dispara SOZINHA no horário, falando em voz alta, sem o "
    "Sr Luan precisar mandar mensagem. Use para QUALQUER pedido do tipo 'me avise', "
    "'me lembra', 'me chama'. "
    "RECORRENTE quando houver intervalo ('de 8 em 8 horas', 'todo dia' = 24h, 'a cada 30 min'). "
    "Sem data final, vale até o Sr Luan mandar parar: NÃO preencha `ate` nesse caso. "
    "`proximo` é o horário do PRÓXIMO aviso: 'HH:MM' (próxima vez que esse horário ocorre), "
    "'+N' (daqui a N minutos) ou 'AAAA-MM-DD HH:MM'. Use a hora atual do [CONTEXTO] para "
    "decidir: se ele disse 'comecei às 00h, de 8 em 8h' e agora são 02:10, o próximo é "
    "proximo='08:00', intervalo_horas=8. Não invente datas. "
    "`confirmacao`: 'feito' = ele precisa dizer que fez (remédio, ligar, reunião, qualquer coisa "
    "importante: é o padrão); 'ouvi' = basta um ok; 'nenhuma' = só avisar. "
    "Para remédio apenas lembre: nunca dê orientação de dose ou horário médico. "
    "Depois de criar, repita ao Sr Luan os horários que a tool devolveu."
)

TOOLS = [
    {"type": "function", "function": {
        "name": "agendar_rotina",
        "description": _DESC_AGENDAR,
        "parameters": {"type": "object", "properties": {
            "motivo": {"type": "string", "description": "O que ele precisa fazer, curto (ex.: 'tomar o remédio')."},
            "proximo": {"type": "string", "description": "Horário do PRÓXIMO aviso: 'HH:MM', '+N' minutos ou 'AAAA-MM-DD HH:MM'."},
            "intervalo_horas": {"type": "number", "description": "Repetir a cada N horas (8 = de 8 em 8h; 24 = todo dia)."},
            "intervalo_minutos": {"type": "integer", "description": "Repetir a cada N minutos (use no lugar de intervalo_horas)."},
            "ate": {"type": "string", "description": "Data/hora final. Omitir = vale até ele mandar parar."},
            "confirmacao": {"type": "string", "enum": ["feito", "ouvi", "nenhuma"]},
            "reaviso_minutos": {"type": "integer", "description": "Minutos entre reavisos sem resposta (padrão 10)."},
            "max_reavisos": {"type": "integer", "description": "Quantos reavisos antes de desistir daquele horário (padrão 5)."},
        }, "required": ["motivo", "proximo"]},
    }},
    {"type": "function", "function": {
        "name": "listar_rotinas",
        "description": "Lista as rotinas/avisos agendados (ativos e pausados) com o próximo horário.",
        "parameters": {"type": "object", "properties": {}},
    }},
    {"type": "function", "function": {
        "name": "cancelar_rotina",
        "description": "Cancela de vez uma rotina/aviso. `rotina` = id ou parte do motivo (pode omitir se só houver uma).",
        "parameters": {"type": "object", "properties": {
            "rotina": {"type": "string"},
        }},
    }},
    {"type": "function", "function": {
        "name": "pausar_rotina",
        "description": "Pausa (pausar=true) ou retoma (pausar=false) uma rotina sem apagá-la.",
        "parameters": {"type": "object", "properties": {
            "rotina": {"type": "string"},
            "pausar": {"type": "boolean"},
        }},
    }},
    {"type": "function", "function": {
        "name": "adiar_aviso",
        "description": "Adia o reaviso de uma rotina que está esperando resposta, por N minutos.",
        "parameters": {"type": "object", "properties": {
            "rotina": {"type": "string"},
            "minutos": {"type": "integer"},
        }},
    }},
    {"type": "function", "function": {
        "name": "confirmar_aviso",
        "description": "Marca como feito o aviso que está esperando confirmação (quando ele disse que já fez, em frase longa).",
        "parameters": {"type": "object", "properties": {
            "rotina": {"type": "string"},
        }},
    }},
]

FUNCTIONS = {
    "agendar_rotina": agendar_rotina,
    "listar_rotinas": listar_rotinas,
    "cancelar_rotina": cancelar_rotina,
    "pausar_rotina": pausar_rotina,
    "adiar_aviso": adiar_aviso,
    "confirmar_aviso": confirmar_aviso,
}
