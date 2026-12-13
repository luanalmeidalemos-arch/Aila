# api/main.py — Coração da API AILA
import asyncio
import os
import sys
import logging

# Garante UTF-8 no console Windows (evita UnicodeEncodeError com emojis em cp1252)
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from fastapi import FastAPI, Request, Depends, HTTPException, Header
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool
from pathlib import Path
import yaml
import ipaddress

# Garante que a pasta 'api' E a raiz do projeto estejam no sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAIZ_PROJETO = os.path.dirname(BASE_DIR)  # C:\Users\Black\Documents\aila-agente
if RAIZ_PROJETO not in sys.path:
    sys.path.insert(0, RAIZ_PROJETO)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from core.log import get_logger, silence_uvicorn_access_info
from api.network_discovery import LAN_SERVICE_TYPE, LanAddressError, LanDiscovery
_log = get_logger("api")
silence_uvicorn_access_info()

# Dicionário global para compartilhar AILA entre todos os módulos
_GLOBALS = {
    "AILA_GLOBAL": None
}

# 1. Carrega config.yaml
with open(os.path.join(BASE_DIR, "config.yaml"), "r", encoding="utf-8") as f:
    CONFIG = yaml.safe_load(f)

# 1.5 Inicializa a AILA UMA ÚNICA VEZ (compartilhada por todos os dispositivos)
_log.debug("inicializando AILA")
try:
    from core.agent import Agent
    _GLOBALS["AILA_GLOBAL"] = Agent(modo="api")
    _log.debug("AILA inicializada")
except Exception as e:
    _log.error("erro ao inicializar AILA: %s: %s", type(e).__name__, e, exc_info=True)
    _GLOBALS["AILA_GLOBAL"] = None
    _GLOBALS["ERRO_BOOT"] = type(e).__name__

# Expõe para acesso externo (compatibilidade)
AILA_GLOBAL = _GLOBALS["AILA_GLOBAL"]

_porta = int(CONFIG.get("porta", 8000))
LAN_DISCOVERY = LanDiscovery(port=_porta)
app = FastAPI(title="AILA API", version="2.0.0")
app.state.lan_discovery = LAN_DISCOVERY
app.state.porta = _porta

# A interface web é servida pelo mesmo host/porta; não precisa de uma origem LAN fixa.
# As origens de loopback permanecem disponíveis para desenvolvimento local.
_cors_origens = [
    f"http://localhost:{_porta}",
    f"http://127.0.0.1:{_porta}",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origens,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# 2. Inclui as rotas (vêm do router.py)
import router
app.include_router(router.router)

import avisos_rotas  # avisos/rotinas em todos os aparelhos (Fase 2)
app.include_router(avisos_rotas.router)


@app.on_event("startup")
async def iniciar_descoberta_local():
    try:
        endereco = await run_in_threadpool(LAN_DISCOVERY.start)
    except LanAddressError as erro:
        _log.error(
            "Não foi possível detectar o IPv4 LAN da AILA: %s "
            "(a API segue no ar em http://0.0.0.0:%s, sem anúncio mDNS)",
            erro,
            _porta,
        )
        return
    except Exception:
        _log.exception("Falha ao inicializar a descoberta de rede local.")
        return
    _log.info(
        "AILA na rede local: http://%s:%s (mDNS %s)",
        endereco,
        _porta,
        LAN_SERVICE_TYPE,
        extra={
            "console_visible": True,
            "console_line": (
                f"AILA na rede local: http://{endereco}:{_porta}"
                f"  (mDNS {LAN_SERVICE_TYPE})"
            ),
        },
    )
    if LAN_DISCOVERY.is_advertised:
        _log.info(
            "AILA disponível na rede local: http://%s:%s (mDNS %s)",
            endereco,
            _porta,
            LAN_SERVICE_TYPE,
        )
    else:
        _log.warning(
            "AILA disponível em http://%s:%s, mas o anúncio mDNS está indisponível.",
            endereco,
            _porta,
        )


@app.on_event("startup")
async def iniciar_agendador():
    """Avisos/rotinas: dispara sozinho no horário (core/agendador.py)."""
    agente = _GLOBALS["AILA_GLOBAL"]
    if agente is None:
        _log.warning("agendador não iniciado: AILA indisponível")
        return
    from core import agendador, avisos
    app.state.agendador_task = asyncio.create_task(
        agendador.loop(lambda rotina, info: avisos.disparar(agente, rotina, info))
    )


@app.on_event("shutdown")
async def parar_agendador():
    tarefa = getattr(app.state, "agendador_task", None)
    if tarefa is not None:
        tarefa.cancel()


@app.on_event("shutdown")
async def parar_descoberta_local():
    await run_in_threadpool(LAN_DISCOVERY.stop)

class ChatSemCache(StaticFiles):
    """Serve a interface sempre fresca: evita o navegador rodar JS antigo após reiniciar."""

    async def get_response(self, path, scope):
        """Responde o arquivo estático desabilitando o cache do navegador."""
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response


# 3. Página de chat
app.mount("/chat", ChatSemCache(directory=os.path.join(BASE_DIR, "chat"), html=True), name="chat")

# 4. Rota raiz
@app.get("/")
def raiz():
    """Redireciona para a interface de chat."""
    return RedirectResponse(url="/chat/main.html", status_code=307)

# 5. Subir o servidor
if __name__ == "__main__":
    import uvicorn
    _log.debug("iniciando servidor API")
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=CONFIG["porta"],
        ws_ping_interval=20,
        ws_ping_timeout=120,
    )
