"""
Remove o system prompt ANTIGO do history.json (primeiro item do array).
No próximo boot, o History.__init__ insere automaticamente o SYSTEM_PROMPT
novo (vindo do config.py -> core/prompts/*.md), que inclui a direção de voz
com tags de emoção para o ElevenLabs.

O histórico de conversa é preservado — só o system prompt é removido.
Uso: python fix_prompt.py
"""

import json
import os

HISTORY = os.path.abspath(os.path.join(os.path.dirname(__file__), "memory", "history.json"))

with open(HISTORY, "r", encoding="utf-8") as f:
    data = json.load(f)

removed = False
if data and data[0].get("role") == "system":
    data.pop(0)
    removed = True

with open(HISTORY, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

total = len(data)
print(f"OK - system prompt antigo removido: {removed}")
print(f"OK - {total} mensagens de histórico preservadas")
