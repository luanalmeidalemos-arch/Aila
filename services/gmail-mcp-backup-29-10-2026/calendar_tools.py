import os
from datetime import datetime, timezone

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

TOKEN_FILE = os.environ.get("GMAIL_TOKEN_FILE", "/data/token.json")


def _servico():
    creds = Credentials.from_authorized_user_file(TOKEN_FILE)
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def _resumir(e: dict) -> dict:
    # Resposta enxuta, para não inflar o payload da AILA
    ini = e.get("start", {})
    fim = e.get("end", {})
    return {
        "titulo": e.get("summary", "(sem título)"),
        "inicio": ini.get("dateTime") or ini.get("date"),
        "fim": fim.get("dateTime") or fim.get("date"),
        "local": e.get("location", ""),
    }


def listar_eventos(inicio: str, fim: str, max_resultados: int = 20) -> list:
    """Eventos entre duas datas. Formato ISO com fuso, ex: 2026-10-30T00:00:00-03:00"""
    resp = _servico().events().list(
        calendarId="primary",
        timeMin=inicio,
        timeMax=fim,
        singleEvents=True,
        orderBy="startTime",
        maxResults=max_resultados,
    ).execute()
    return [_resumir(e) for e in resp.get("items", [])]


def proximos_eventos(max_resultados: int = 5) -> list:
    """Próximos eventos a partir de agora."""
    agora = datetime.now(timezone.utc).isoformat()
    resp = _servico().events().list(
        calendarId="primary",
        timeMin=agora,
        singleEvents=True,
        orderBy="startTime",
        maxResults=max_resultados,
    ).execute()
    return [_resumir(e) for e in resp.get("items", [])]