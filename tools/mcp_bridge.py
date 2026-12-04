"""
Ponte MCP — conecta a servidores MCP (Model Context Protocol) e expõe
as ferramentas deles como se fossem tools nativas da AILA.

Servidores HTTP (Obsidian, Figma, Gmail local) e STDIO (GitHub, navegador)
mantêm conexões persistentes em threads/event loops próprios.
"""

import asyncio
import atexit
import json
import ssl
import sys
import threading
from contextlib import AsyncExitStack
from pathlib import Path

import httpx2

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

from core.log import get_logger

_log = get_logger("mcp")

from config import (
    BASE_FOLDER,
    GITHUB_TOKEN,
    OBSIDIAN_MCP_URL,
    OBSIDIAN_MCP_TOKEN,
)


# ---------------------------------------------------------------------------
# Asyncio no Windows
# ---------------------------------------------------------------------------

if sys.platform == "win32":
    asyncio.set_event_loop_policy(
        asyncio.WindowsProactorEventLoopPolicy()
    )


# ---------------------------------------------------------------------------
# Configuração HTTP
# ---------------------------------------------------------------------------

class HttpServerSpec:
    def __init__(
        self,
        url: str,
        token: str = "",
        connect_timeout: int = 30,
    ):
        self.url = url
        self.token = token
        self.connect_timeout = connect_timeout


def _certificado_obsidian_context() -> ssl.SSLContext:
    """Confia no certificado autoassinado do plugin instalado no vault local."""
    caminho = (
        Path(BASE_FOLDER)
        / ".obsidian"
        / "plugins"
        / "obsidian-local-rest-api"
        / "data.json"
    )
    try:
        configuracao = json.loads(caminho.read_text(encoding="utf-8"))
        certificado = configuracao.get("crypto", {}).get("cert")
        if not certificado:
            raise ValueError("certificado ausente na configuração do plugin")
        contexto = ssl.create_default_context()
        contexto.load_verify_locations(cadata=certificado)
        return contexto
    except Exception as erro:
        raise RuntimeError(
            f"Não foi possível carregar o certificado MCP do Obsidian: {erro}"
        ) from erro


# ---------------------------------------------------------------------------
# Servidores MCP
# ---------------------------------------------------------------------------

# Tempo (segundos) que um servidor STDIO tem para subir e fazer o handshake.
# 60s porque o Playwright (navegador) e o mais lento para iniciar.
STDIO_CONNECT_TIMEOUT = 60

MCP_SERVERS = {

    "github": StdioServerParameters(
        command="npx",
        args=[
            "-y",
            "@modelcontextprotocol/server-github",
        ],
        env={
            "GITHUB_PERSONAL_ACCESS_TOKEN": GITHUB_TOKEN,
        },
    ),

    "navegador": StdioServerParameters(
        command="npx",
        args=[
            "-y",
            "@playwright/mcp@latest",
        ],
    ),

    # Execução de comandos no PC (npx -y mcp-server-commands)
    "commands": StdioServerParameters(
        command="npx",
        args=[
            "-y",
            "mcp-server-commands",
        ],
    ),

    "obsidian": HttpServerSpec(
        url=OBSIDIAN_MCP_URL,
        token=OBSIDIAN_MCP_TOKEN,
    ),

    # Gmail MCP local rodando no Docker
    "gmail": HttpServerSpec(
        url="http://127.0.0.1:8765/mcp",
        token="",
    ),
    
        # Grafo de conhecimento do codigo (Graphify). Gerado com:
    #   graphify extract . --code-only    (e graphify update . depois de editar codigo)
    "grafo": StdioServerParameters(
        command=r"C:\Users\Black\.local\bin\graphify-mcp.exe",
        args=[r"C:\Users\Black\Documents\aila-agente\graphify-out\graph.json"],
    ),
}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _detalhar_erro(e: Exception) -> str:
    if hasattr(e, "exceptions") and e.exceptions:
        return _detalhar_erro(e.exceptions[0])

    if (
        isinstance(e, TimeoutError)
        or type(e).__name__ == "TimeoutError"
    ):
        return (
            "tempo esgotado esperando resposta do servidor "
            "(pode estar lento pra iniciar, ou travado)"
        )

    return f"{type(e).__name__}: {e}"


def _extrair_schema(tool) -> dict:
    return (
        getattr(tool, "inputSchema", None)
        or getattr(tool, "input_schema", None)
        or {
            "type": "object",
            "properties": {},
        }
    )


def _extrair_lista_tools(result):
    return getattr(result, "tools", result)


# ---------------------------------------------------------------------------
# Estado global das conexões persistentes
# ---------------------------------------------------------------------------

_mcp_clients = {}
_mcp_loops = {}
_mcp_readys = {}
_mcp_queues = {}
_mcp_errors = {}

# Controla a thread de inicialização de cada servidor.
_mcp_threads = {}

# Impede inicializações simultâneas do mesmo servidor.
_mcp_start_locks = {}

_mcp_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Thread/event loop persistente por servidor
# ---------------------------------------------------------------------------

def _mcp_loop_thread(nome: str, server_spec):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    async def _rodar():
        async with AsyncExitStack() as stack:

            # HTTP MCP
            if isinstance(server_spec, HttpServerSpec):
                headers = {}

                if server_spec.token:
                    headers["Authorization"] = (
                        f"Bearer {server_spec.token}"
                    )

                client_options = {
                    "headers": headers,
                    "follow_redirects": True,
                    "timeout": httpx2.Timeout(
                        connect=30.0,
                        read=300.0,
                        write=30.0,
                        pool=30.0,
                    ),
                }
                if nome == "obsidian" and server_spec.url.lower().startswith("https://"):
                    client_options["verify"] = _certificado_obsidian_context()

                http_client = await stack.enter_async_context(
                    httpx2.AsyncClient(**client_options)
                )

                transport = await stack.enter_async_context(
                    streamable_http_client(
                        server_spec.url,
                        http_client=http_client,
                    )
                )

                read = transport[0]
                write = transport[1]

            # STDIO MCP
            else:
                transport = await stack.enter_async_context(
                    stdio_client(server_spec)
                )

                read = transport[0]
                write = transport[1]

            session = await stack.enter_async_context(
                ClientSession(read, write)
            )

            # Handshake MCP
            await session.initialize()

            with _mcp_lock:
                _mcp_clients[nome] = session
                _mcp_loops[nome] = loop
                _mcp_errors.pop(nome, None)
                _mcp_readys[nome].set()

            # Mantém a sessão viva.
            while True:
                item = await _mcp_queues[nome].get()

                if item is None:
                    break

    try:
        loop.run_until_complete(_rodar())

    except Exception as e:
        with _mcp_lock:
            _mcp_errors[nome] = e

            if nome in _mcp_readys:
                _mcp_readys[nome].set()

        _log.error("erro MCP: %s", type(e).__name__)

    finally:
        with _mcp_lock:
            _mcp_clients.pop(nome, None)
            _mcp_loops.pop(nome, None)

        try:
            loop.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Cliente MCP
# ---------------------------------------------------------------------------

def _get_mcp_client(nome: str):
    # Valida o servidor e obtém seu bloqueio individual.
    with _mcp_lock:
        if nome not in MCP_SERVERS:
            raise ValueError(
                f"Servidor MCP '{nome}' não configurado"
            )

        start_lock = _mcp_start_locks.setdefault(
            nome,
            threading.Lock(),
        )

    # Apenas uma chamada por servidor pode controlar sua inicialização.
    with start_lock:

        with _mcp_lock:
            if nome in _mcp_clients:
                return _mcp_clients[nome]

            thread = _mcp_threads.get(nome)

            # Só inicia outra thread se não houver uma inicialização
            # anterior ainda em andamento.
            if thread is None or not thread.is_alive():

                _mcp_errors.pop(nome, None)

                _mcp_readys[nome] = threading.Event()
                _mcp_queues[nome] = asyncio.Queue()

                thread = threading.Thread(
                    target=_mcp_loop_thread,
                    args=(nome, MCP_SERVERS[nome]),
                    daemon=True,
                    name=f"mcp-{nome}",
                )

                _mcp_threads[nome] = thread
                thread.start()

            # Se já existe uma inicialização em andamento,
            # reutiliza o evento dela.
            ready = _mcp_readys[nome]

            spec = MCP_SERVERS[nome]
            timeout = (
                spec.connect_timeout
                if isinstance(spec, HttpServerSpec)
                else STDIO_CONNECT_TIMEOUT
            )

        # Aguarda fora do lock global.
        if not ready.wait(timeout=timeout):
            raise TimeoutError(
                f"Timeout conectando servidor MCP '{nome}'"
            )

        with _mcp_lock:
            erro = _mcp_errors.get(nome)

            if erro is not None:
                raise RuntimeError(
                    f"Falha ao inicializar MCP '{nome}': "
                    f"{_detalhar_erro(erro)}"
                )

            client = _mcp_clients.get(nome)

            if client is None:
                raise RuntimeError(
                    f"Servidor MCP '{nome}' terminou "
                    "sem criar ClientSession."
                )

            return client
        
# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def carregar_ferramentas_mcp() -> list[dict]:
    """
    Carrega as ferramentas de todos os servidores MCP configurados.
    Retorna schemas no formato OpenAI function calling.
    """

    todas_tools = []

    for nome in MCP_SERVERS:
        try:
            client = _get_mcp_client(nome)
            loop = _mcp_loops[nome]

            future = asyncio.run_coroutine_threadsafe(
                client.list_tools(),
                loop,
            )

            result = future.result(timeout=30)
            tools = _extrair_lista_tools(result)

            for tool in tools:
                todas_tools.append({
                    "type": "function",
                    "function": {
                        "name": f"mcp_{nome}_{tool.name}",
                        "description": (
                            f"[MCP:{nome}] "
                            f"{tool.description or ''}"
                        ),
                        "parameters": _extrair_schema(tool),
                    },
                })

        except Exception as e:
            _log.error("erro MCP: %s", type(e).__name__)

    return todas_tools


def chamar_ferramenta_mcp(
    nome_completo: str,
    **kwargs,
):
    """
    Exemplo:
        mcp_gmail_search_emails
        mcp_github_list_repos
    """

    partes = nome_completo.split("_", 2)

    if len(partes) != 3 or partes[0] != "mcp":
        raise ValueError(
            f"Nome de tool MCP inválido: {nome_completo}"
        )

    servidor = partes[1]
    tool_name = partes[2]

    client = _get_mcp_client(servidor)
    loop = _mcp_loops[servidor]

    future = asyncio.run_coroutine_threadsafe(
        client.call_tool(tool_name, kwargs),
        loop,
    )


    try:
        return future.result(timeout=60)

    except TimeoutError as e:
        future.cancel()

        raise RuntimeError(
            f"Timeout chamando MCP {nome_completo}: "
            "a operação ultrapassou 60 segundos. "
            "O cancelamento foi solicitado, mas o servidor "
            "pode ainda estar processando a operação."
        ) from e

    except Exception as e:
        raise RuntimeError(
            f"Erro chamando MCP {nome_completo}: "
            f"{_detalhar_erro(e)}"
        ) from e


def encerrar_conexoes_mcp():
    with _mcp_lock:
        itens = list(_mcp_queues.items())
        loops = dict(_mcp_loops)

    for nome, queue in itens:
        try:
            loop = loops.get(nome)

            if loop and loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    queue.put(None),
                    loop,
                )

        except Exception:
            pass


atexit.register(encerrar_conexoes_mcp)
