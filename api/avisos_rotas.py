"""
Rotas dos avisos da AILA (api/avisos_rotas.py).

  GET  /api/avisos/stream    canal SSE: cada aparelho aberto recebe os avisos
  POST /api/avisos/tocou     o aparelho diz que o áudio tocou (ou foi bloqueado)
  POST /api/avisos/confirmar botão "Já fiz" / "Ok"
  POST /api/avisos/adiar     botão "Adiar"
  POST /api/avisos/resposta  texto transcrito da voz ("já tomei", "daqui a 10 min")
  GET  /api/avisos/rotinas   lista as rotinas (para uma tela futura)

Mesma autenticação do router.py: header 'Authorization: Bearer <AILA_API_TOKEN>'.
(O canal é SSE e não WebSocket porque o chat já usa fetch + Bearer; o
navegador só não consegue mandar header em EventSource, por isso o cliente
lê o stream com fetch.)
"""
import asyncio
import hmac
import json
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from core import agendador, avisos
from core.log import get_logger

log = get_logger("avisos_rotas")


def _token_valido(request: Request) -> None:
    from config import AILA_API_TOKEN
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "Token de autorização ausente ou inválido")
    token = auth[len("Bearer "):].strip()
    if not hmac.compare_digest(token.encode("utf-8"), str(AILA_API_TOKEN).encode("utf-8")):
        raise HTTPException(401, "Token inválido")


router = APIRouter(
    prefix="/api/avisos", tags=["Avisos"], dependencies=[Depends(_token_valido)]
)

_PING_S = 15


class Toque(BaseModel):
    aviso_id: str
    ok: bool = True
    cliente: Optional[str] = None
    motivo: Optional[str] = None


class Resposta(BaseModel):
    texto: str
    rotina_id: Optional[str] = None


class AcaoRotina(BaseModel):
    rotina_id: Optional[str] = None
    minutos: int = 10


def _sse(evento: dict) -> str:
    return f"data: {json.dumps(evento, ensure_ascii=False)}\n\n"


@router.get("/stream")
async def stream(request: Request, cliente: str = ""):
    cliente_id = (cliente or uuid.uuid4().hex)[:40]
    loop = asyncio.get_running_loop()
    fila: asyncio.Queue = asyncio.Queue(maxsize=50)
    avisos.hub.registrar(cliente_id, loop, fila)

    async def gerador():
        try:
            yield _sse({"tipo": "pronto", "cliente": cliente_id})
            em_aberto = agendador.avisos_em_aberto()
            if em_aberto:   # aba aberta depois do aviso ainda mostra o banner
                yield _sse({"tipo": "estado", "avisos": em_aberto})
            while True:
                if await request.is_disconnected():
                    break
                try:
                    evento = await asyncio.wait_for(fila.get(), timeout=_PING_S)
                    yield _sse(evento)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            avisos.hub.remover(cliente_id, fila)

    return StreamingResponse(
        gerador(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/tocou")
def tocou(req: Toque):
    avisos.hub.marcar_toque(req.aviso_id, req.ok)
    if not req.ok:
        log.info("aparelho %s não conseguiu tocar o aviso %s (%s)",
                 (req.cliente or "?")[:8], req.aviso_id, req.motivo or "sem motivo")
    return {"ok": True}


@router.post("/confirmar")
def confirmar(req: AcaoRotina):
    try:
        r = agendador.confirmar(req.rotina_id)
    except agendador.ErroRotina as e:
        raise HTTPException(404, str(e))
    return {
        "ok": True,
        "estado": r["estado"],
        "proximo": r["proximo"] if r["estado"] == "ativa" else None,
    }


@router.post("/adiar")
def adiar(req: AcaoRotina):
    try:
        agendador.adiar(req.rotina_id, req.minutos)
    except agendador.ErroRotina as e:
        raise HTTPException(404, str(e))
    return {"ok": True, "minutos": req.minutos}


@router.post("/resposta")
def resposta(req: Resposta):
    """Texto transcrito da voz do Sr Luan em resposta a um aviso."""
    if not agendador.ha_aguardando():
        return {"tratada": False, "ja_resolvido": True}
    fala, resultado = agendador.tratar_resposta_ex(
        req.texto, rotina_id=req.rotina_id, max_palavras=12)
    tratada = fala is not None
    if not tratada:
        fala = avisos.DICA_NAO_ENTENDI
    return {"tratada": tratada, "resultado": resultado, "resposta": fala,
            "audio_b64": avisos.audio_b64(fala)}


@router.get("/rotinas")
def rotinas():
    return [
        {**r, "descricao": agendador.descrever(r)}
        for r in agendador.listar()
    ]
