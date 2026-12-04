#!/usr/bin/env python3
"""Resume latencias do turnos.jsonl e, como fallback, do antigo latencia.log."""

import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TURNOS = ROOT / "logs" / "turnos.jsonl"
LOG_ANTIGO = ROOT / "logs" / "latencia.log"
DURACAO = re.compile(r"^\[LAT\](?: \[([0-9a-fA-F]{6})\])? (.+): ([0-9]+(?:\.[0-9]+)?) ms$")
RESUMO = re.compile(
    r"^\[LAT\](?: \[([0-9a-fA-F]{6})\])? RESUMO \| STT=(.*?) \| LLM=(.*?) \| TTS=(.*?) "
    r"\| TOTAL=(.*?) \| chars_resposta=(\d+|-)$"
)
VALOR = re.compile(r"^([0-9]+(?:\.[0-9]+)?) ms$")
ETAPAS_JSONL = (
    "fim_fala->stt_pronto_ms", "stt_pronto->inicio_stream_ms",
    "inicio_stream->primeiro_token_ms", "primeiro_token->primeiro_audio_ms",
    "total_ate_primeiro_audio_ms",
)


def imprimir_estatisticas(titulo, amostras):
    titulo = titulo.encode("ascii", "backslashreplace").decode("ascii")
    if not amostras:
        print(f"{titulo}: sem amostras")
        return
    print(
        f"{titulo}: media={statistics.mean(amostras):.2f} ms | "
        f"mediana={statistics.median(amostras):.2f} ms | "
        f"minimo={min(amostras):.2f} ms | maximo={max(amostras):.2f} ms | "
        f"quantidade={len(amostras)}"
    )


def carregar_jsonl(caminho=TURNOS):
    por_etapa = {nome: [] for nome in ETAPAS_JSONL}
    por_etapa["chamadas_llm.duracao_ms"] = []
    por_etapa["tools.duracao_ms"] = []
    for linha in caminho.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            turno = json.loads(linha)
        except json.JSONDecodeError:
            continue
        for nome in ETAPAS_JSONL:
            valor = turno.get(nome)
            if isinstance(valor, (int, float)):
                por_etapa[nome].append(float(valor))
        for chamada in turno.get("chamadas_llm", []):
            valor = chamada.get("duracao_ms")
            if isinstance(valor, (int, float)):
                por_etapa["chamadas_llm.duracao_ms"].append(float(valor))
        for tool in turno.get("tools", []):
            valor = tool.get("duracao_ms")
            if isinstance(valor, (int, float)):
                por_etapa["tools.duracao_ms"].append(float(valor))
    return por_etapa


def carregar_legado(caminho=LOG_ANTIGO):
    etapas = {}
    for linha in caminho.read_text(encoding="utf-8", errors="replace").splitlines():
        medida = DURACAO.match(linha)
        if medida:
            _, etapa, ms = medida.groups()
            etapas.setdefault(etapa, []).append(float(ms))
    return etapas


def main():
    if TURNOS.exists():
        etapas = carregar_jsonl()
        origem = TURNOS
    elif LOG_ANTIGO.exists():
        etapas = carregar_legado()
        origem = LOG_ANTIGO
    else:
        print(f"Arquivo nao encontrado: {TURNOS} (fallback: {LOG_ANTIGO})")
        return
    print(f"Amostras por etapa - {origem}")
    for etapa in sorted(etapas):
        imprimir_estatisticas(etapa, etapas[etapa])


if __name__ == "__main__":
    main()
