#!/usr/bin/env python3
"""Diagnostico offline do payload da AILA. Nao executa tools nem acessa APIs."""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

# A importacao de Agent so carrega funcoes/schemas. O construtor, que inicializa MCP,
# nao e chamado. Invocamos o proprio metodo _contexto_llm sobre um objeto sem init.
from core.agent import Agent, _selecionar_tools  # noqa: E402
from memory.history import History  # noqa: E402
from config import SYSTEM_PROMPT  # noqa: E402


def safe_preview(text: str, size: int = 80) -> str:
    text = str(text or "")[:size]
    # Nao exibe credenciais ou conteudo que tenha cara de segredo.
    text = re.sub(r"(?i)(api[_ -]?key|token|secret|password|authorization)(\s*[:=]\s*)[^\s,;]+", r"\1\2[REDACTED]", text)
    text = re.sub(r"\b(sk-[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9_-]{8,}|github_pat_[A-Za-z0-9_]+)\b", "[REDACTED]", text)
    text = text.replace("\n", " ").replace("\r", " ")
    return text


def read_history() -> list:
    path = ROOT / "memory" / "history.json"
    if not path.exists():
        raise SystemExit(f"Historico nao encontrado: {path}")
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise SystemExit("Formato inesperado em memory/history.json (esperava lista).")
    return data


def main() -> None:
    history = read_history()
    # Nao chama History.__init__ para nao gravar/corrigir o arquivo salvo.
    h = History.__new__(History)
    h.messages = history
    h.contexto_tempo_turno = None
    agent = Agent.__new__(Agent)
    agent.history = h

    latest_user = next((m.get("content", "") for m in reversed(history)
                        if isinstance(m, dict) and m.get("role") == "user"), "")
    # Mesma janela/limites e mesma montagem de hora + instrucao de voz de producao.
    voz_path = ROOT / "core" / "prompts" / "voz.md"
    voice_instructions = voz_path.read_text(encoding="utf-8").strip() if voz_path.exists() else ""
    context = Agent._contexto_llm(agent, instrucoes_adicionais=voice_instructions)

    # O seletor nao chama ferramenta: retorna apenas schemas atualmente registrados.
    tools = _selecionar_tools(latest_user, history) if latest_user else []
    tools_chars = len(json.dumps(tools, ensure_ascii=False, default=str)) if tools else 0

    # Quebra do prompt real por arquivos de prompt, mantendo qualquer prompt historico
    # ou texto nao identificado como componente proprio.
    system_text = str(context[0].get("content", "")) if context and context[0].get("role") == "system" else ""
    blocks = []
    remaining = system_text
    prompt_files = ["personalidade.md", "regras.md", "ferramentas.md", "ajustes_aprendidos.md", "CAPACIDADES_ATUAIS.md"]
    prompt_dir = ROOT / "core" / "prompts"
    for name in prompt_files:
        p = prompt_dir / name
        if not p.exists():
            continue
        body = p.read_text(encoding="utf-8").strip()
        if body and body in remaining:
            blocks.append((name, body))
            remaining = remaining.replace(body, "\n", 1)
    if voice_instructions and voice_instructions in remaining:
        blocks.append(("instrucoes_adicionais (voz.md)", voice_instructions))
        remaining = remaining.replace(voice_instructions, "\n", 1)
    if remaining.strip():
        blocks.append(("separadores, sufixo e/ou prompt historico/outros", remaining.strip()))

    # Distribui contagens de chars por role; texto de hora esta prefixado na ultima msg user.
    by_role = defaultdict(int)
    tool_msgs = []
    dynamic_text = ""
    for i, msg in enumerate(context):
        role = msg.get("role", "(sem role)")
        serialized = json.dumps(msg, ensure_ascii=False, default=str)
        by_role[role] += len(serialized)
        if role == "tool":
            tool_msgs.append((i, msg, len(serialized)))
        if role == "user" and "[CONTEXTO] Agora " in str(msg.get("content", "")):
            dynamic_text = "[CONTEXTO] Agora " + str(msg["content"]).split("[CONTEXTO] Agora ", 1)[1].split("\n\n", 1)[0]

    components = []
    for name, body in blocks:
        components.append((name, len(body)))
    # Schema system contabiliza formatacao de mensagem; componentes reportados sao corpo.
    if tools:
        components.append((f"definicoes de tools ({len(tools)} schemas; payload serializado)", tools_chars))
    if dynamic_text:
        components.append(("contexto de hora/data (prefixado na ultima msg user)", len(dynamic_text)))
    for role in ("user", "assistant", "tool"):
        if by_role.get(role):
            role_chars = by_role[role]
            if role == "user" and dynamic_text:
                role_chars = max(0, role_chars - len(dynamic_text))
            components.append((f"historico role={role} (serializado)", role_chars))
    total = sum(n for _, n in components)
    actual = len(json.dumps(context, ensure_ascii=False, default=str)) + tools_chars
    # Diferença cobre serialização JSON e campos estruturais das mensagens do prompt.
    if actual > total:
        components.append(("estrutura/serializacao JSON restante", actual - total))
        total = actual
    print("\nCOMPONENTES (chars e tokens estimados chars/4; percentuais sobre componentes abaixo)")
    print(f"{'componente':58} {'chars':>10} {'tokens~':>10} {'%':>7}")
    for name, chars in components:
        pct = (chars / total * 100) if total else 0
        print(f"{name[:58]:58} {chars:10d} {chars // 4:10d} {pct:6.1f}%")
    print(f"{'TOTAL medido':58} {total:10d} {total // 4:10d} {100 if total else 0:6.1f}%")
    print(f"Payload serializado medido (inclui estrutura JSON): {actual} chars / {actual // 4} tokens estimados")

    print("\n15 MAIORES MENSAGENS (preview limitado e redigido)")
    print("idx role       tool                         chars   preview")
    indexed = sorted(enumerate(context), key=lambda pair: len(json.dumps(pair[1], ensure_ascii=False, default=str)), reverse=True)[:15]
    for idx, msg in indexed:
        content = str(msg.get("content") or "")
        size = len(json.dumps(msg, ensure_ascii=False, default=str))
        print(f"{idx:3} {str(msg.get('role','?')):10} {str(msg.get('name',''))[:28]:28} {size:7}   {safe_preview(content)!r}")

    long_tools = sum(1 for _, msg, _ in tool_msgs if len(str(msg.get("content") or "")) > 2000)
    print(f"\nResultados tool: {len(tool_msgs)}; acima de 2.000 chars: {long_tools}")

    print("\nDUPLICACOES / TRECHOS QUASE IGUAIS")
    candidates = [(name, body) for name, body in blocks if len(body) >= 80]
    # mensagens e blocos de prompt: compara texto completo; ocultamos os textos no relatorio.
    for role in ("user", "assistant", "tool"):
        for i, msg in enumerate(context):
            if msg.get("role") == role and len(str(msg.get("content") or "")) >= 80:
                origin = f"msg#{i} {role}"
                if msg.get("name"):
                    origin += f" tool={msg['name']}"
                if msg.get("tool_calls"):
                    names = [((tc.get("function") or {}).get("name", "?")) for tc in msg["tool_calls"]]
                    origin += " chamadas=" + ",".join(names)
                candidates.append((origin, str(msg.get("content") or "")))
    found = False
    seen = set()
    for i, (name_a, text_a) in enumerate(candidates):
        for name_b, text_b in candidates[i + 1:]:
            if text_a == text_b:
                key = tuple(sorted((name_a, name_b)))
                if key not in seen:
                    print(f"identicos: {name_a} <-> {name_b} ({len(text_a)} chars); preview={safe_preview(text_a)!r}")
                    seen.add(key); found = True
            elif len(text_a) >= 160 and len(text_b) >= 160:
                ratio = SequenceMatcher(None, text_a, text_b, autojunk=True).quick_ratio()
                if ratio >= 0.92:
                    key = tuple(sorted((name_a, name_b)))
                    if key not in seen:
                        print(f"quase iguais (~{ratio:.0%}): {name_a} <-> {name_b}")
                        seen.add(key); found = True
    if not found:
        print("Nenhuma duplicacao relevante encontrada.")

    print("\nTEXTO DINAMICO NO SYSTEM PROMPT")
    print("O contexto de hora/data e prefixado na ultima mensagem user, nao no system prompt.")
    print("instrucoes_adicionais de voz sao estaticas (voz.md); nenhum contador/data dinamico identificado no system prompt.")
    print(f"Hora/data detectada no historico enviado: {'sim' if dynamic_text else 'nao'}; posicao: inicio da ultima mensagem user. Voz e anexada ao fim do system prompt.")
    print("\nTOOLS: schemas atuais selecionados para a ultima mensagem:")
    print(", ".join((t.get("function") or {}).get("name", "?") for t in tools) or "nenhuma")
    print("Obs.: schemas MCP que so existem apos carregar servidor MCP nao sao descobertos neste modo offline.")
    print("Nenhuma tool foi executada; nenhum arquivo de historico foi gravado.")


if __name__ == "__main__":
    main()
