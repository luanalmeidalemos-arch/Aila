#!/usr/bin/env python3
"""Mede prompt e schemas localmente, sem chamar LLM/API ou inicializar MCPs."""
from __future__ import annotations

import contextlib
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FILES = (
    "regras.md", "ferramentas.md", "ajustes_aprendidos.md",
    "CAPACIDADES_ATUAIS.md", "personalidade.md", "voz.md",
)

# Índices seguem a ordem dos cabeçalhos (ou entradas datadas) no arquivo.
CATEGORIES = {
    "regras.md": ["A", "A", "B", "B", "B", "B", "B", "A", "A", "B", "B", "B", "B", "B"],
    "ferramentas.md": ["C", "D", "C", "B", "B", "B", "B", "D", "C"],
    "ajustes_aprendidos.md": ["B", "B", "C", "C", "C", "C", "C", "C", "C", "C", "B", "D", "C"],
    "CAPACIDADES_ATUAIS.md": ["C", "C", "B", "D", "C", "B"],
    "personalidade.md": ["A"] * 7,
    "voz.md": ["B"],
}


def sections(filename: str, text: str) -> list[tuple[str, str]]:
    if filename == "ajustes_aprendidos.md":
        marks = list(re.finditer(r"(?m)^- \(", text))
        if marks:
            return [
                (f"Entrada datada {i + 1}: {text[m.start():].splitlines()[0][2:]}" ,
                 text[m.start(): marks[i + 1].start() if i + 1 < len(marks) else len(text)])
                for i, m in enumerate(marks)
            ]
    marks = list(re.finditer(r"(?m)^#{1,6}\s+.*$", text))
    if not marks:
        return [("Arquivo inteiro (sem cabeçalhos)", text)]
    result = []
    for i, mark in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        result.append((mark.group().strip(), text[mark.start():end]))
    return result


def tok(chars: int) -> int:
    return round(chars / 3.2)


def measure_sections() -> dict[str, list[tuple[str, str, int, int]]]:
    measured = {}
    for filename in FILES:
        body = (ROOT / "core" / "prompts" / filename).read_text(encoding="utf-8")
        parts = sections(filename, body)
        cats = CATEGORIES[filename]
        if len(parts) != len(cats):
            raise RuntimeError(f"{filename}: {len(parts)} seções, {len(cats)} categorias")
        measured[filename] = [
            (title, cat, len(section), tok(len(section)))
            for (title, section), cat in zip(parts, cats)
        ]
    return measured


def measure_simple_payloads() -> None:
    from config import SYSTEM_PROMPT
    from core.agent import _selecionar_tools, contexto_tempo
    from tools.registry import TOOLS

    voice = (ROOT / "core" / "prompts" / "voz.md").read_text(encoding="utf-8").strip()
    capacidades = (ROOT / "core" / "prompts" / "CAPACIDADES_ATUAIS.md").read_text(encoding="utf-8")
    match = re.search(r"MCPs ativos \((\d+) ferramentas", capacidades)
    runtime_count = len(TOOLS) + int(match.group(1)) if match else len(TOOLS)
    print("\nBASE POR COMPONENTE PARA AS QUATRO MENSAGENS")
    print("Cenário | system base | voz | schemas selecionados/registry | schemas chars | base chars | tokens~")
    for message in ("aila", "bom dia"):
        # O seletor é puro local; ocultamos apenas seu print de diagnóstico.
        with contextlib.redirect_stdout(io.StringIO()):
            selected = _selecionar_tools(message, [{"role": "user", "content": message}])
        schema_chars = (
            len(json.dumps(selected, ensure_ascii=False, default=str)) if selected else 0
        )
        for voice_mode in (False, True):
            voice_chars = len("\n\n---\n\n" + voice) if voice_mode else 0
            base_chars = len(SYSTEM_PROMPT) + voice_chars + schema_chars
            label = f'{message!r} / {"voz" if voice_mode else "texto"}'
            denominator = runtime_count
            print(
                f"{label} | {len(SYSTEM_PROMPT)} | {voice_chars} | "
                f"{len(selected)}/{denominator} | {schema_chars} | {base_chars} | {tok(base_chars)}"
            )
            timestamp = contexto_tempo()
            user_content = f"{timestamp}\n\n{message}"
            system_content = SYSTEM_PROMPT + ("\n\n---\n\n" + voice if voice_mode else "")
            messages = [
                {"role": "system", "content": system_content},
                {"role": "user", "content": user_content},
            ]
            full = len(json.dumps(messages, ensure_ascii=False, default=str)) + schema_chars
            print(f"  chamada 1 com mensagem + hora: {full} chars / {tok(full)} tokens~")

    # Simula o tamanho do classificador de conversa para uma resposta exemplo.
    # O conteúdo gerado não é conhecido offline; 200 chars serve como referência.
    answer = "x" * 200
    classifier_text = (
        "\n\nTAREFA DE CONTROLE DA CONVERSA: considere todo o contexto acima, "
        "especialmente a mensagem mais recente do usuario e sua resposta final. "
        "Decida se o dialogo deve continuar ou se a interacao foi concluida. "
        "Uma despedida ou agradecimento pode encerrar quando nao houver outro pedido; "
        "se houver uma nova pergunta ou intencao pendente, continue. Nao decida por "
        "palavras isoladas. Responda exclusivamente com continuar ou encerrar."
    )
    class_user = "Classifique agora o estado da conversa. Retorne somente continuar ou encerrar."
    print("\nCLASSIFICADOR API (resposta exemplo de 200 chars; tools=None)")
    timestamp = contexto_tempo()
    for message in ("aila", "bom dia"):
        conversation = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{timestamp}\n\n{message}"},
            {"role": "assistant", "content": answer},
            {"role": "user", "content": class_user},
        ]
        conversation[0]["content"] += classifier_text
        size = len(json.dumps(conversation, ensure_ascii=False, default=str))
        print(f"{message!r}: {size} chars / {tok(size)} tokens~")


def main() -> None:
    measured = measure_sections()
    print("SEÇÕES: caracteres e tokens estimados (chars / 3,2)")
    totals = {category: 0 for category in "ABCD"}
    for filename in FILES:
        print(f"\n[{filename}]")
        for title, category, chars, tokens in measured[filename]:
            totals[category] += chars
            print(f"{category} | {chars:5} chars | {tokens:5} tokens~ | {title}")
    print("\nTOTAIS POR CATEGORIA")
    for category in "ABCD":
        print(f"{category}: {totals[category]} chars | {tok(totals[category])} tokens~")
    print(f"A (núcleo): {totals['A']} chars | {tok(totals['A'])} tokens~")
    for category in "BCD":
        print(f"A + categoria {category} completa: {totals['A'] + totals[category]} chars | {tok(totals['A'] + totals[category])} tokens~")
    measure_simple_payloads()


if __name__ == "__main__":
    main()
