"""
reparar_history_auto.py

Verifica e repara automaticamente problemas comuns em memory/history.json:

- faz backup antes de alterar
- remove metadados específicos de provider (reasoning_content etc.)
- converte content inválido para string
- remove tool results duplicados dentro do mesmo bloco
- insere tool results faltantes
- remove tools órfãs que não pertencem a um assistant com tool_calls
- preserva todo o resto do histórico

Uso:
    python reparar_history_auto.py
"""

import json
import os
import shutil
from datetime import datetime

RAIZ = os.path.dirname(os.path.abspath(__file__))
HISTORY = os.path.join(RAIZ, "memory", "history.json")
PASTA_BACKUP = os.path.join(RAIZ, "memory", "backups_history")

CAMPOS_PROVIDER = {
    "reasoning_content",
    "reasoning",
    "annotations",
    "refusal",
    "audio",
}


def carregar():
    if not os.path.exists(HISTORY):
        raise FileNotFoundError(f"history.json não encontrado em: {HISTORY}")

    with open(HISTORY, "r", encoding="utf-8") as f:
        dados = json.load(f)

    if not isinstance(dados, list):
        raise ValueError("history.json precisa conter uma lista de mensagens.")

    return dados


def backup():
    os.makedirs(PASTA_BACKUP, exist_ok=True)
    data = datetime.now().strftime("%Y%m%d_%H%M%S")
    destino = os.path.join(PASTA_BACKUP, f"history_{data}.json")
    shutil.copy2(HISTORY, destino)
    return destino


def normalizar_content(msg):
    alterou = False

    if "content" not in msg:
        if msg.get("role") in ("assistant", "user", "tool", "system"):
            msg["content"] = ""
            alterou = True
        return alterou

    content = msg.get("content")

    if content is None:
        msg["content"] = ""
        return True

    if isinstance(content, (str, list)):
        return False

    msg["content"] = json.dumps(content, ensure_ascii=False, default=str)
    return True


def limpar_campos_provider(messages):
    removidos = 0

    for msg in messages:
        if not isinstance(msg, dict):
            continue

        for campo in CAMPOS_PROVIDER:
            if campo in msg:
                del msg[campo]
                removidos += 1

    return removidos


def normalizar_contents(messages):
    corrigidos = 0

    for msg in messages:
        if isinstance(msg, dict) and normalizar_content(msg):
            corrigidos += 1

    return corrigidos


def reparar_blocos_tools(messages):
    """
    Reconstrói o histórico mantendo blocos de tool calling válidos.

    Regra:
      assistant(tool_calls)
      -> zero ou mais tool imediatamente seguintes

    Para cada tool_call:
      - mantém no máximo 1 resposta
      - se faltar resposta, insere CANCELADA/INTERROMPIDA

    Tools que aparecem fora de um bloco válido são descartadas.
    """
    novo = []
    faltantes = 0
    duplicadas = 0
    orfas = 0

    i = 0

    while i < len(messages):
        msg = messages[i]

        if not isinstance(msg, dict):
            i += 1
            continue

        role = msg.get("role")

        # Tool isolada: não pode existir fora de um bloco assistant(tool_calls)
        if role == "tool":
            orfas += 1
            i += 1
            continue

        novo.append(msg)

        # Mensagem normal
        if role != "assistant" or not msg.get("tool_calls"):
            i += 1
            continue

        tool_calls = msg.get("tool_calls") or []

        esperados = []
        nomes = {}

        for call in tool_calls:
            if not isinstance(call, dict):
                continue

            tid = call.get("id")
            if not tid:
                continue

            esperados.append(tid)
            nomes[tid] = (
                (call.get("function") or {}).get("name")
                or "tool_desconhecida"
            )

        # Coleta apenas tools imediatamente seguintes
        j = i + 1
        bloco_tools = []

        while j < len(messages):
            prox = messages[j]

            if not isinstance(prox, dict) or prox.get("role") != "tool":
                break

            bloco_tools.append(prox)
            j += 1

        por_id = {}

        for tool_msg in bloco_tools:
            tid = tool_msg.get("tool_call_id")

            if tid not in esperados:
                orfas += 1
                continue

            if tid in por_id:
                duplicadas += 1
                continue

            por_id[tid] = tool_msg

        # Mantém exatamente uma resposta para cada tool_call
        for tid in esperados:
            if tid in por_id:
                novo.append(por_id[tid])
            else:
                novo.append({
                    "role": "tool",
                    "tool_call_id": tid,
                    "name": nomes.get(tid, "tool_desconhecida"),
                    "content": (
                        "CANCELADA_AUTOMATICAMENTE: a chamada de ferramenta "
                        "ficou sem resultado registrado no histórico, provavelmente "
                        "por interrupção, travamento ou encerramento da AILA."
                    ),
                })
                faltantes += 1

        i = j

    return novo, faltantes, duplicadas, orfas


def validar(messages):
    problemas = []

    i = 0
    while i < len(messages):
        msg = messages[i]

        if not isinstance(msg, dict):
            problemas.append(f"messages[{i}] não é objeto")
            i += 1
            continue

        role = msg.get("role")

        if role == "tool":
            problemas.append(f"tool órfã em messages[{i}]")
            i += 1
            continue

        if role == "assistant" and msg.get("tool_calls"):
            esperados = [
                tc.get("id")
                for tc in (msg.get("tool_calls") or [])
                if isinstance(tc, dict) and tc.get("id")
            ]

            recebidos = []
            j = i + 1

            while j < len(messages):
                prox = messages[j]
                if not isinstance(prox, dict) or prox.get("role") != "tool":
                    break
                recebidos.append(prox.get("tool_call_id"))
                j += 1

            if set(recebidos) != set(esperados):
                problemas.append(
                    f"bloco messages[{i}] inválido: "
                    f"esperados={esperados}, recebidos={recebidos}"
                )

            if len(recebidos) != len(set(recebidos)):
                problemas.append(
                    f"bloco messages[{i}] contém tool_call_id duplicado"
                )

            i = j
            continue

        i += 1

    return problemas


def salvar(messages):
    with open(HISTORY, "w", encoding="utf-8") as f:
        json.dump(messages, f, ensure_ascii=False, indent=2)


def main():
    print("=" * 60)
    print("AILA — Reparador automático de history.json")
    print("=" * 60)

    messages = carregar()
    total_antes = len(messages)

    caminho_backup = backup()
    print(f"Backup criado: {caminho_backup}")

    campos = limpar_campos_provider(messages)
    contents = normalizar_contents(messages)

    messages, faltantes, duplicadas, orfas = reparar_blocos_tools(messages)

    problemas = validar(messages)

    if problemas:
        print()
        print("ERRO: ainda existem problemas após o reparo:")
        for p in problemas[:20]:
            print(" -", p)
        print()
        print("O history.json NÃO foi sobrescrito.")
        print("Use o backup e revise manualmente.")
        return

    salvar(messages)

    print()
    print("Reparo concluído com sucesso.")
    print(f"Mensagens antes: {total_antes}")
    print(f"Mensagens depois: {len(messages)}")
    print(f"Campos de provider removidos: {campos}")
    print(f"Contents normalizados: {contents}")
    print(f"Tool results faltantes inseridos: {faltantes}")
    print(f"Tool results duplicados removidos: {duplicadas}")
    print(f"Tools órfãs removidas: {orfas}")
    print()
    print("Validação final: OK")
    print("Pode iniciar a AILA normalmente.")
    print("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print()
        print(f"ERRO: {type(e).__name__}: {e}")
        print("Nenhuma alteração intencional foi feita sem backup.")
