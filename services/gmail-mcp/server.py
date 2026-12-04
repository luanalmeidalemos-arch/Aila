import base64
import json
import os
from email.header import decode_header
from email.message import EmailMessage
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from mcp.server.mcpserver import MCPServer

import calendar_tools as agenda

TOKEN_FILE = Path(os.getenv("GMAIL_TOKEN_FILE", "/data/token.json"))
SCOPES = [
    "https://mail.google.com/",
    "https://www.googleapis.com/auth/calendar.readonly",
]

mcp = MCPServer("AILA Gmail")


def _credentials() -> Credentials:
    if not TOKEN_FILE.exists():
        raise RuntimeError(
            "Google ainda não foi autorizado. Rode primeiro: "
            "docker compose run --rm --service-ports gmail-auth"
        )

    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")

    if not creds.valid:
        raise RuntimeError("Token do Google inválido. Rode a autenticação novamente.")

    return creds


def _gmail():
    return build(
        "gmail",
        "v1",
        credentials=_credentials(),
        cache_discovery=False,
    )


def _header(headers: list[dict], name: str) -> str:
    target = name.lower()
    for item in headers:
        if item.get("name", "").lower() == target:
            return item.get("value", "")
    return ""


def _decode_header_value(value: str) -> str:
    """Decodifica encoded-words RFC 2047 (ex: =?UTF-8?B?...?=) dos headers.

    Sem isso, assuntos com acentos/emoji chegam como texto cru ilegível.
    """
    if not value:
        return ""
    parts = decode_header(value)
    out = []
    for part, charset in parts:
        if isinstance(part, bytes):
            out.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            out.append(part)
    return "".join(out)


def _decode_body(data: str) -> str:
    if not data:
        return ""
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding).decode(
        "utf-8",
        errors="replace",
    )


def _extract_text(payload: dict) -> str:
    mime_type = payload.get("mimeType", "")
    body = payload.get("body", {})

    if mime_type == "text/plain" and body.get("data"):
        return _decode_body(body["data"])

    parts = payload.get("parts", [])

    # Prefere texto puro.
    for part in parts:
        if part.get("mimeType") == "text/plain":
            text = _extract_text(part)
            if text:
                return text

    # Fallback: percorre subpartes.
    for part in parts:
        text = _extract_text(part)
        if text:
            return text

    # Último fallback para mensagens simples.
    if body.get("data"):
        return _decode_body(body["data"])

    return ""


def _message_summary(message: dict) -> dict:
    payload = message.get("payload", {})
    headers = payload.get("headers", [])

    return {
        "id": message.get("id"),
        "thread_id": message.get("threadId"),
        "from": _decode_header_value(_header(headers, "From")),
        "to": _decode_header_value(_header(headers, "To")),
        "subject": _decode_header_value(_header(headers, "Subject")),
        "date": _decode_header_value(_header(headers, "Date")),
        "snippet": message.get("snippet", ""),
        "labels": message.get("labelIds", []),
        "body": _extract_text(payload),
    }


# ---------------------------------------------------------------------------
# ATENÇÃO (24/08/2026): ensure_ascii=True em TODOS os json.dumps de propósito.
# O wire (streamable-http) fica 100% ASCII (\uXXXX), o que elimina mojibake
# quando o cliente decodifica com cp1252/latin-1. O parser JSON reconverte
# para Unicode corretamente.
# ---------------------------------------------------------------------------


@mcp.tool()
def search_emails(query: str = "", max_results: int = 10) -> str:
    """Busca e-mails usando a mesma sintaxe de pesquisa do Gmail."""
    max_results = max(1, min(max_results, 50))
    service = _gmail()

    result = service.users().messages().list(
        userId="me",
        q=query or None,
        maxResults=max_results,
    ).execute()

    items = []
    for item in result.get("messages", []):
        message = service.users().messages().get(
            userId="me",
            id=item["id"],
            format="metadata",
            metadataHeaders=["From", "To", "Subject", "Date"],
        ).execute()
        items.append(_message_summary(message))

    return json.dumps(items, ensure_ascii=True, indent=2)


@mcp.tool()
def get_email(message_id: str) -> str:
    """Lê um e-mail completo pelo ID."""
    message = _gmail().users().messages().get(
        userId="me",
        id=message_id,
        format="full",
    ).execute()

    return json.dumps(
        _message_summary(message),
        ensure_ascii=True,
        indent=2,
    )


@mcp.tool()
def get_thread(thread_id: str) -> str:
    """Lê todas as mensagens de uma conversa/thread."""
    thread = _gmail().users().threads().get(
        userId="me",
        id=thread_id,
        format="full",
    ).execute()

    messages = [
        _message_summary(message)
        for message in thread.get("messages", [])
    ]

    return json.dumps(messages, ensure_ascii=True, indent=2)


@mcp.tool()
def list_labels() -> str:
    """Lista os marcadores/labels disponíveis no Gmail."""
    result = _gmail().users().labels().list(userId="me").execute()
    labels = [
        {
            "id": label.get("id"),
            "name": label.get("name"),
            "type": label.get("type"),
        }
        for label in result.get("labels", [])
    ]
    return json.dumps(labels, ensure_ascii=True, indent=2)


def _raw_email(
    to: str,
    subject: str,
    body: str,
    cc: str = "",
    bcc: str = "",
) -> str:
    message = EmailMessage()
    message["To"] = to
    message["Subject"] = subject

    if cc:
        message["Cc"] = cc
    if bcc:
        message["Bcc"] = bcc

    message.set_content(body)

    return base64.urlsafe_b64encode(
        message.as_bytes()
    ).decode("utf-8")


@mcp.tool()
def create_draft(
    to: str,
    subject: str,
    body: str,
    cc: str = "",
    bcc: str = "",
) -> str:
    """Cria um rascunho no Gmail."""
    result = _gmail().users().drafts().create(
        userId="me",
        body={
            "message": {
                "raw": _raw_email(to, subject, body, cc, bcc)
            }
        },
    ).execute()

    return json.dumps(
        {
            "status": "draft_created",
            "draft_id": result.get("id"),
            "message_id": result.get("message", {}).get("id"),
        },
        ensure_ascii=True,
    )


@mcp.tool()
def send_email(
    to: str,
    subject: str,
    body: str,
    cc: str = "",
    bcc: str = "",
) -> str:
    """Envia um e-mail imediatamente."""
    result = _gmail().users().messages().send(
        userId="me",
        body={
            "raw": _raw_email(to, subject, body, cc, bcc)
        },
    ).execute()

    return json.dumps(
        {
            "status": "sent",
            "message_id": result.get("id"),
            "thread_id": result.get("threadId"),
        },
        ensure_ascii=True,
    )


@mcp.tool()
def trash_email(message_id: str) -> str:
    """Move um e-mail para a lixeira."""
    result = _gmail().users().messages().trash(
        userId="me",
        id=message_id,
    ).execute()

    return json.dumps(
        {
            "status": "trashed",
            "message_id": result.get("id", message_id),
        },
        ensure_ascii=True,
    )


@mcp.tool()
def untrash_email(message_id: str) -> str:
    """Remove um e-mail da lixeira."""
    result = _gmail().users().messages().untrash(
        userId="me",
        id=message_id,
    ).execute()

    return json.dumps(
        {
            "status": "restored",
            "message_id": result.get("id", message_id),
        },
        ensure_ascii=True,
    )


@mcp.tool()
def delete_email(message_id: str, confirm: bool = False) -> str:
    """
    Exclui um e-mail permanentemente.
    Requer confirm=True porque essa operação não pode ser desfeita.
    """
    if not confirm:
        return json.dumps(
            {
                "status": "confirmation_required",
                "message_id": message_id,
                "message": (
                    "Exclusão permanente não executada. "
                    "Chame novamente com confirm=true."
                ),
            },
            ensure_ascii=True,
        )

    _gmail().users().messages().delete(
        userId="me",
        id=message_id,
    ).execute()

    return json.dumps(
        {
            "status": "deleted_permanently",
            "message_id": message_id,
        },
        ensure_ascii=True,
    )


@mcp.tool()
def mark_as_read(message_id: str) -> str:
    """Marca um e-mail como lido."""
    _gmail().users().messages().modify(
        userId="me",
        id=message_id,
        body={"removeLabelIds": ["UNREAD"]},
    ).execute()

    return json.dumps(
        {
            "status": "read",
            "message_id": message_id,
        },
        ensure_ascii=True,
    )


@mcp.tool()
def mark_as_unread(message_id: str) -> str:
    """Marca um e-mail como não lido."""
    _gmail().users().messages().modify(
        userId="me",
        id=message_id,
        body={"addLabelIds": ["UNREAD"]},
    ).execute()

    return json.dumps(
        {
            "status": "unread",
            "message_id": message_id,
        },
        ensure_ascii=True,
    )


def _calendar_service():
    return build(
        "calendar",
        "v3",
        credentials=_credentials(),
        cache_discovery=False,
    )


@mcp.tool()
def listar_eventos(inicio: str, fim: str, max_resultados: int = 20) -> str:
    """Lista eventos da Agenda entre duas datas ISO (ex: 2026-10-30T00:00:00-03:00)."""
    eventos = agenda.listar_eventos(_calendar_service(), inicio, fim, max_resultados)
    return json.dumps(eventos, ensure_ascii=True, indent=2)


@mcp.tool()
def proximos_eventos(max_resultados: int = 5) -> str:
    """Lista os proximos eventos da Agenda a partir de agora."""
    eventos = agenda.proximos_eventos(_calendar_service(), max_resultados)
    return json.dumps(eventos, ensure_ascii=True, indent=2)


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=int(os.getenv("MCP_PORT", "8765")),
        stateless_http=True,
        json_response=True,
    )
