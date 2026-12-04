"""
Utilitários de normalização de argumentos de tool calls.

A LLM às vezes gera tool calls no formato aninhado:
    {"arguments": {"caminho": "..."}}
ou até com o valor como string JSON:
    {"arguments": "{\"caminho\": \"...\"}"}
em vez do formato direto esperado:
    {"caminho": "..."}

Sem essa normalização, func(**args) recebe uma keyword inesperada
'arguments' e estoura TypeError — que alguns agentes tentam "consertar"
repetindo a chamada, gerando loop infinito de tool calls.

CORREÇÃO (31/08/2026): o caso com valor STRING JSON não era desaninhado
pela versão anterior (só tratava dict), causando o erro recorrente
"got an unexpected keyword argument 'arguments'". Agora ambos os casos
são cobertos via _extrair_dict().
"""

import json


def _extrair_dict(valor):
    """Converte o valor interno de 'arguments' para dict, se possível.

    Aceita dict direto ou string JSON que represente um dict.
    Retorna None se não for conversível.
    """
    if isinstance(valor, dict):
        return valor
    if isinstance(valor, str):
        try:
            decodificado = json.loads(valor)
            if isinstance(decodificado, dict):
                return decodificado
        except (ValueError, TypeError):
            pass
    return None


def normalizar_argumentos(args):
    """Desaninha argumentos quando a LLM envelopa tudo em 'arguments'.

    Casos cobertos:
      {"arguments": {"caminho": "x"}}          -> {"caminho": "x"}
      {"arguments": "{\"caminho\": \"x\"}"}    -> {"caminho": "x"}
      {"arguments": {"arguments": {...}}}      -> desaninha recursivamente
      {"arguments": {...}, "outra_chave": ...} -> ainda desaninha se 'arguments' existir

    Se não houver envelope (ou o envelope não for conversível),
    retorna args intacto.
    """
    if not isinstance(args, dict):
        return args

    # Desaninha enquanto houver uma chave "arguments" no dict —
    # cobre tanto o envelope único quanto aninhamento duplo, e também
    # o caso de vir com chaves extras junto de "arguments".
    visto = 0
    while isinstance(args, dict) and "arguments" in args and visto < 5:
        interno = _extrair_dict(args["arguments"])
        if interno is None:
            break
        args = interno
        visto += 1

    return args
