"""Funções de leitura da Agenda do Google.

Este módulo não importa nada de server.py (evita import circular):
o serviço autenticado é sempre recebido como primeiro parâmetro.
"""

from datetime import datetime, timezone


def _resumir(e: dict) -> dict:
    """Reduz um evento ao essencial, sem inflar o payload da AILA."""
    ini = e.get("start", {})
    fim = e.get("end", {})
    return {
        "titulo": e.get("summary", "(sem título)"),
        "inicio": ini.get("dateTime") or ini.get("date"),
        "fim": fim.get("dateTime") or fim.get("date"),
        "local": e.get("location", ""),
    }


def listar_eventos(service, inicio: str, fim: str, max_resultados: int = 20) -> list:
    """Eventos entre duas datas. Formato ISO com fuso, ex: 2026-10-30T00:00:00-03:00"""
    resp = service.events().list(
        calendarId="primary",
        timeMin=inicio,
        timeMax=fim,
        singleEvents=True,
        orderBy="startTime",
        maxResults=max_resultados,
    ).execute()
    return [_resumir(e) for e in resp.get("items", [])]


def proximos_eventos(service, max_resultados: int = 5) -> list:
    """Próximos eventos a partir de agora."""
    agora = datetime.now(timezone.utc).isoformat()
    resp = service.events().list(
        calendarId="primary",
        timeMin=agora,
        singleEvents=True,
        orderBy="startTime",
        maxResults=max_resultados,
    ).execute()
    return [_resumir(e) for e in resp.get("items", [])]
