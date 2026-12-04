"""
sanitize_history.py

Corrige o erro:
  "An assistant message with 'tool_calls' must be followed by tool messages
   responding to each 'tool_call_id'."

Esse erro acontece quando o histórico de mensagens tem uma mensagem do
assistant com `tool_calls`, mas a(s) mensagem(ns) `tool` correspondente(s)
não estão presentes logo em seguida (por exemplo, porque a chamada foi
interrompida, ou porque a troca de provedor cortou/reordenou o histórico).

Uso:
    from sanitize_history import sanitize_messages
    messages = sanitize_messages(messages)
    # agora é seguro mandar `messages` pra qualquer provedor (Groq, OpenRouter, etc.)
"""

from typing import Any


def sanitize_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Remove mensagens 'assistant' com tool_calls que não tenham todas as
    respostas 'tool' correspondentes logo em seguida no histórico.

    Também remove mensagens 'tool' órfãs (sem um tool_call correspondente
    antes delas), que causariam outro tipo de erro 400.
    """
    sanitized: list[dict[str, Any]] = []
    i = 0
    n = len(messages)

    while i < n:
        msg = messages[i]

        # Mensagem 'tool' sem um assistant/tool_calls precedente já tratado -> descarta
        if msg.get("role") == "tool":
            i += 1
            continue

        # Mensagem assistant com tool_calls: precisa validar as respostas
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            expected_ids = {tc["id"] for tc in msg["tool_calls"] if "id" in tc}
            found_ids: set[str] = set()

            j = i + 1
            tool_responses: list[dict[str, Any]] = []
            while j < n and messages[j].get("role") == "tool":
                tool_msg = messages[j]
                tc_id = tool_msg.get("tool_call_id")
                if tc_id in expected_ids:
                    found_ids.add(tc_id)
                    tool_responses.append(tool_msg)
                j += 1

            if found_ids == expected_ids and expected_ids:
                # Tudo certo: mantém a mensagem assistant + todas as respostas tool
                sanitized.append(msg)
                sanitized.extend(tool_responses)
            else:
                # tool_calls órfãos: descarta a mensagem assistant E quaisquer
                # respostas tool parciais que vieram junto (senão ficam órfãs)
                pass

            i = j  # pula pro próximo bloco, já consumimos as mensagens tool
            continue

        # Mensagem normal (system/user/assistant sem tool_calls)
        sanitized.append(msg)
        i += 1

    return sanitized


def sanitize_messages_debug(messages: list[dict]) -> list[dict]:
    """Versão com log — útil durante a integração pra confirmar que está funcionando."""
    antes = len(messages)
    resultado = sanitize_messages(messages)
    depois = len(resultado)
    if depois != antes:
        print(f"[sanitize_history] removidas {antes - depois} mensagem(ns) órfã(s) de tool_calls")
    return resultado


if __name__ == "__main__":
    # Teste rápido
    example = [
        {"role": "system", "content": "Você é a AILA."},
        {"role": "user", "content": "Que horas são?"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "get_time"}}],
        },
        # Resposta tool FALTANDO propositalmente -> deve ser removida
        {"role": "user", "content": "E agora, trocando de provedor..."},
    ]

    fixed = sanitize_messages(example)
    import json
    print(json.dumps(fixed, indent=2, ensure_ascii=False))
