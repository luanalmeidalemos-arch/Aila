# api/router.py — Rotas da API AILA
from fastapi import APIRouter, HTTPException, Depends, Request, WebSocket, Query
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from typing import Optional, List
import base64, datetime, os, sys, re, json, time, uuid
import threading
import re
from contextvars import ContextVar
from pathlib import Path
from starlette.concurrency import run_in_threadpool
from core.latencia import ColetarLatencias, Timer, log_resumo
from core.llm_client import (
    contexto_turno_llm, limpar_ultima_chamada_llm, request_id_llm,
    ultima_chamada_llm,
)
from core.log import get_logger, turno_context, update_turn, record_warning, record_classifier, mark_time
from core.eventos import atividade as classificar_atividade
from memory.conversations import ConversationNotFound, ConversationStore
from memory.history import History

router = APIRouter(prefix="/api", tags=["AILA"])
log = get_logger("router")
_AGENT_LOCK = threading.Lock()
_SUPRIMIR_RESUMO_LATENCIA = ContextVar("aila_suprimir_resumo_latencia", default=False)
_CHARS_RESPOSTA_LATENCIA = ContextVar("aila_chars_resposta_latencia", default=None)
_CONVERSATION_STORE = None
_CONVERSATION_STORE_LOCK = threading.Lock()
AUDIO_MESSAGES_DIR = Path(__file__).resolve().parents[1] / "data" / "voice_messages"
_AUDIO_MAX_BYTES = 25 * 1024 * 1024
_AUDIO_MIME_EXTENSIONS = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "mp4",
    "audio/wav": "wav",
}
_AUDIO_FILE_PATTERN = re.compile(
    r"(?P<year>\d{4})(?P<month>0[1-9]|1[0-2])-(?P<id>[0-9a-f]{32})\."
    r"(?P<extension>webm|ogg|mp4|wav)\Z"
)


def _ler_instrucoes_voz() -> str:
    caminho = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "core", "prompts", "voz.md",
    )
    try:
        with open(caminho, "r", encoding="utf-8") as arquivo:
            return arquivo.read().strip()
    except OSError as erro:
        log.warning("nao foi possivel carregar prompt de voz: %s", type(erro).__name__)
        return ""


def _medir_latencia(funcao):
    """Mede os endpoints de texto e voz, sem interferir no retorno."""
    import inspect
    from functools import wraps

    etapa_total = (
        "TOTAL texto→resposta" if funcao.__name__ == "chat"
        else "TOTAL texto→áudio pronto"
    )

    def finalizar(valores, resultado):
        chars = _CHARS_RESPOSTA_LATENCIA.get()
        log_resumo(valores, chars)

    if inspect.iscoroutinefunction(funcao):
        @wraps(funcao)
        async def async_wrapper(*args, **kwargs):
            if _SUPRIMIR_RESUMO_LATENCIA.get():
                return await funcao(*args, **kwargs)
            with ColetarLatencias() as valores:
                token_chars = _CHARS_RESPOSTA_LATENCIA.set(None)
                resultado = None
                try:
                    with Timer(etapa_total):
                        resultado = await funcao(*args, **kwargs)
                    return resultado
                finally:
                    finalizar(valores, resultado)
                    _CHARS_RESPOSTA_LATENCIA.reset(token_chars)
        return async_wrapper

    @wraps(funcao)
    def sync_wrapper(*args, **kwargs):
        if _SUPRIMIR_RESUMO_LATENCIA.get():
            return funcao(*args, **kwargs)
        with ColetarLatencias() as valores:
            token_chars = _CHARS_RESPOSTA_LATENCIA.set(None)
            resultado = None
            try:
                with Timer(etapa_total):
                    resultado = funcao(*args, **kwargs)
                return resultado
            finally:
                finalizar(valores, resultado)
                _CHARS_RESPOSTA_LATENCIA.reset(token_chars)
    return sync_wrapper


@router.websocket("/voice/wake")
async def voz_continua_wake(websocket: WebSocket):
    """Fluxo autenticado de wake word e transcrição local em tempo real."""
    from api.wakeword import websocket_wakeword

    await websocket_wakeword(websocket)

# Pasta permitida para operações de arquivo
RAIZ_PERMITIDA = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
)

def validar_caminho(caminho: str) -> str:
    """Garante que o caminho resolvido está dentro da RAIZ_PERMITIDA."""
    if not caminho:
        raise HTTPException(400, "caminho obrigatório")
    caminho_abs = os.path.abspath(caminho)
    if not caminho_abs.startswith(RAIZ_PERMITIDA):
        raise HTTPException(403, f"Acesso negado: caminho fora da área permitida ({RAIZ_PERMITIDA})")
    return caminho_abs

# Modelos
class Comando(BaseModel):
    acao: str
    caminho: Optional[str] = None
    conteudo: Optional[str] = None

class AudioMensagem(BaseModel):
    file: str
    mime: str
    duration_ms: int
    size_bytes: int
    transcript: str

class Mensagem(BaseModel):
    role: str
    content: str
    audio: Optional[AudioMensagem] = None

class Dispositivo(BaseModel):
    id: str
    tipo: str
    plataforma: str

class RequisicaoChat(BaseModel):
    messages: List[Mensagem]
    device: Optional[Dispositivo] = None
    continuous_voice: bool = False
    conversation_id: Optional[str] = None

class RequisicaoRenomearConversa(BaseModel):
    title: str

class RequisicaoTextoParaAudio(BaseModel):
    text: str

# ---------------------------------------------------------------------------
# Autenticação — valida token Bearer enviado pelo front
# ---------------------------------------------------------------------------
def _token_valido(request: Request) -> None:
    """
    Valida o header 'Authorization: Bearer <token>' contra AILA_API_TOKEN
    (definido no .env, fallback em config.py). Qualquer rota protegida
    que não passe por aqui recebe 401.
    """
    from config import AILA_API_TOKEN
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "Token de autorização ausente ou inválido")
    token = auth[len("Bearer "):].strip()
    if token != AILA_API_TOKEN:
        raise HTTPException(401, "Token inválido")

def get_aila():
    """Retorna a instância global da AILA (compartilhada por todos os dispositivos)."""
    if 'api.main' in sys.modules:
        main_module = sys.modules['api.main']
        if hasattr(main_module, '_GLOBALS'):
            aila = main_module._GLOBALS.get("AILA_GLOBAL")
            if aila:
                return aila
    _modulo_main = sys.modules.get('api.main')
    _motivo = (getattr(_modulo_main, "_GLOBALS", None) or {}).get("ERRO_BOOT")
    if _motivo:
        raise HTTPException(500, f"AILA não foi inicializada (falha no boot: {_motivo}). Veja o log do servidor.")
    raise HTTPException(500, "AILA não foi inicializada. Reinicie o servidor.")

def get_conversation_store():
    """Return the shared SQLite repository; it has no active-chat state."""
    global _CONVERSATION_STORE
    if _CONVERSATION_STORE is None:
        with _CONVERSATION_STORE_LOCK:
            if _CONVERSATION_STORE is None:
                _CONVERSATION_STORE = ConversationStore()
    return _CONVERSATION_STORE


def resolve_conversation(conversation_id: str = None, store=None, *, modality: str = "text"):
    """Resolve or create a conversation record without loading mutable history."""
    store = store or get_conversation_store()
    if conversation_id is None:
        conversation = store.create_conversation(modality=modality)
    else:
        if not re.fullmatch(r"[0-9a-fA-F]{32}", conversation_id):
            raise HTTPException(422, "conversation_id inválido.")
        conversation = store.get_conversation(conversation_id)
        if conversation is None:
            raise HTTPException(404, "Conversa não encontrada.")
        if conversation["status"] != "active":
            raise HTTPException(409, "A conversa está arquivada.")
    if conversation.get("modality", "legacy") != modality:
        raise HTTPException(409, "A conversa pertence a outro modo de conversa.")
    return conversation


def resolve_voice_conversation(conversation_id: str = None, store=None):
    store = store or get_conversation_store()
    active = store.get_or_create_voice_conversation()
    if conversation_id is not None and conversation_id != active["id"]:
        raise HTTPException(409, "A sessÃ£o de voz foi reiniciada. Atualize a interface.")
    return active


def open_conversation_history(conversation_id: str = None, store=None, *, modality: str = "text"):
    """Resolve or create a conversation and return its isolated History."""
    store = store or get_conversation_store()
    conversation = (resolve_voice_conversation(conversation_id, store=store) if modality == "voice"
                    else resolve_conversation(conversation_id, store=store, modality=modality))
    try:
        history = History.for_conversation(conversation["id"], store=store)
    except ConversationNotFound as error:
        raise HTTPException(404, "Conversa não encontrada.") from error
    return conversation, history


def _titulo_automatico(texto: str) -> str:
    return " ".join((texto or "").split())[:72].rstrip() or "Nova conversa"


def _require_text_conversation(conversation_id: str):
    conversation = get_conversation_store().get_conversation(conversation_id)
    if conversation is None or conversation.get("modality") != "text":
        raise HTTPException(404, "Conversa não encontrada.")


def _caminho_audio_mensagem(nome_arquivo: str) -> Path:
    correspondencia = _AUDIO_FILE_PATTERN.fullmatch(nome_arquivo or "")
    if correspondencia is None:
        raise HTTPException(404, "Áudio não encontrado.")
    partes = correspondencia.groupdict()
    caminho = (
        AUDIO_MESSAGES_DIR
        / partes["year"]
        / partes["month"]
        / nome_arquivo
    ).resolve()
    raiz = AUDIO_MESSAGES_DIR.resolve()
    if os.path.commonpath((str(raiz), str(caminho))) != str(raiz):
        raise HTTPException(404, "Áudio não encontrado.")
    return caminho


def _validar_audio_mensagem(audio: Optional[AudioMensagem], texto: str) -> None:
    if audio is None:
        return
    correspondencia = _AUDIO_FILE_PATTERN.fullmatch(audio.file or "")
    if (
        correspondencia is None
        or audio.mime not in _AUDIO_MIME_EXTENSIONS
        or correspondencia.group("extension") != _AUDIO_MIME_EXTENSIONS.get(audio.mime)
        or audio.duration_ms < 0
        or audio.duration_ms > 300_000
        or audio.size_bytes < 1
        or audio.size_bytes > _AUDIO_MAX_BYTES
        or audio.transcript != texto
    ):
        raise HTTPException(422, "Os dados do áudio anexado são inválidos.")
    caminho = _caminho_audio_mensagem(audio.file)
    if not caminho.is_file() or caminho.stat().st_size != audio.size_bytes:
        raise HTTPException(422, "O arquivo de áudio anexado não está disponível. Grave novamente.")


def _anexar_audio_mensagem(
    history: History,
    primeiro_indice: int,
    texto: str,
    audio: Optional[AudioMensagem],
) -> None:
    if audio is None:
        return
    for mensagem in reversed(history.messages[primeiro_indice:]):
        if mensagem.get("role") == "user" and mensagem.get("content") == texto:
            mensagem["audio"] = audio.model_dump()
            history.persist()
            return


def _atualizar_titulo_inicial(store, conversation, texto: str):
    if conversation["title"] == "Nova conversa" and conversation["message_count"] <= 1:
        return store.rename_conversation(conversation["id"], _titulo_automatico(texto))
    return conversation


def _limpar_estado_agente(conversation_id: str):
    try:
        aila = get_aila()
    except HTTPException:
        return
    limpar = getattr(aila, "limpar_estado_conversa", None)
    if callable(limpar):
        limpar(conversation_id)


@router.post("/conversations", dependencies=[Depends(_token_valido)])
def criar_conversa(req: RequisicaoRenomearConversa = None):
    titulo = (req.title.strip() if req else "") or "Nova conversa"
    conversation = get_conversation_store().create_conversation(titulo)
    return {"ok": True, "conversation_id": conversation["id"], "conversation": conversation}


@router.get("/voice/conversation", dependencies=[Depends(_token_valido)])
def obter_conversa_voz():
    conversation = resolve_voice_conversation()
    return {"ok": True, "conversation_id": conversation["id"], "conversation": conversation}


@router.post("/voice/conversation/reset", dependencies=[Depends(_token_valido)])
def reiniciar_conversa_voz():
    with _AGENT_LOCK:
        conversation = get_conversation_store().reset_voice_conversation()
    return {"ok": True, "conversation_id": conversation["id"], "conversation": conversation}


@router.post("/chat/audio/transcribe", dependencies=[Depends(_token_valido)])
async def transcrever_audio_chat(request: Request):
    tamanho_informado = request.headers.get("content-length")
    try:
        tamanho = int(tamanho_informado) if tamanho_informado else None
    except ValueError as error:
        raise HTTPException(400, "O tamanho do áudio informado é inválido.") from error
    if tamanho is not None and tamanho > _AUDIO_MAX_BYTES:
        raise HTTPException(413, "O áudio excede o limite de 25 MB.")

    tipo_mime = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if tipo_mime not in ("audio/wav", "audio/x-wav"):
        raise HTTPException(415, "A transcrição local exige WAV mono de 16 kHz. Tente novamente pelo controle de gravação.")

    audio = await request.body()
    if not audio:
        raise HTTPException(400, "Nenhum áudio foi recebido.")
    if len(audio) > _AUDIO_MAX_BYTES:
        raise HTTPException(413, "O áudio excede o limite de 25 MB.")

    try:
        from api.voice import transcrever_audio
        transcricao = await run_in_threadpool(transcrever_audio, audio, tipo_mime)
    except ValueError as error:
        raise HTTPException(422, f"Não foi possível transcrever o áudio: {error}") from error
    except Exception as error:
        log.error("Falha na transcrição do áudio de texto: %s", type(error).__name__)
        raise HTTPException(502, "Falha ao transcrever o áudio. Tente novamente.") from error
    if not transcricao or not transcricao.strip():
        raise HTTPException(422, "Não reconheci fala nesse áudio. Tente gravar novamente.")

    return {"ok": True, "transcript": transcricao.strip()}


@router.post("/chat/audio", dependencies=[Depends(_token_valido)])
async def salvar_audio_chat(request: Request):
    tamanho_informado = request.headers.get("content-length")
    try:
        tamanho = int(tamanho_informado) if tamanho_informado else None
    except ValueError as error:
        raise HTTPException(400, "O tamanho do áudio informado é inválido.") from error
    if tamanho is not None and tamanho > _AUDIO_MAX_BYTES:
        raise HTTPException(413, "O áudio excede o limite de 25 MB.")

    tipo_mime = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if tipo_mime == "audio/x-wav":
        tipo_mime = "audio/wav"
    extensao = _AUDIO_MIME_EXTENSIONS.get(tipo_mime)
    if extensao is None:
        raise HTTPException(415, "Formato de áudio não suportado. Grave novamente em WAV, WebM, OGG ou MP4.")
    try:
        duracao_ms = int(request.headers.get("x-audio-duration-ms", "0"))
    except ValueError as error:
        raise HTTPException(400, "A duração do áudio informada é inválida.") from error
    if duracao_ms < 0 or duracao_ms > 300_000:
        raise HTTPException(413, "A gravação deve ter no máximo 5 minutos.")

    audio = await request.body()
    if not audio:
        raise HTTPException(400, "Nenhum áudio foi recebido.")
    if len(audio) > _AUDIO_MAX_BYTES:
        raise HTTPException(413, "O áudio excede o limite de 25 MB.")

    agora = datetime.datetime.now()
    nome_arquivo = f"{agora:%Y%m}-{uuid.uuid4().hex}.{extensao}"
    caminho = _caminho_audio_mensagem(nome_arquivo)
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        descritor = os.open(caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descritor, "wb") as arquivo:
            arquivo.write(audio)
    except OSError as error:
        log.error("Falha ao salvar áudio de mensagem: %s", type(error).__name__)
        raise HTTPException(500, "Não foi possível salvar o áudio gravado. Tente novamente.") from error

    return {"ok": True, "audio": {
        "file": nome_arquivo,
        "mime": tipo_mime,
        "duration_ms": duracao_ms,
        "size_bytes": len(audio),
    }}


@router.get("/chat/audio/{nome_arquivo}", dependencies=[Depends(_token_valido)])
def obter_audio_chat(nome_arquivo: str):
    caminho = _caminho_audio_mensagem(nome_arquivo)
    if not caminho.is_file():
        raise HTTPException(404, "Áudio não encontrado.")
    extensao = caminho.suffix.lstrip(".")
    tipo_mime = next(
        mime for mime, mime_extensao in _AUDIO_MIME_EXTENSIONS.items()
        if mime_extensao == extensao
    )
    return FileResponse(caminho, media_type=tipo_mime, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/conversations", dependencies=[Depends(_token_valido)])
def listar_conversas(
    include_archived: bool = False,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    conversas = get_conversation_store().list_conversations(include_archived=include_archived, modality="text")
    total = len(conversas)
    return {
        "conversations": conversas[offset:offset + limit],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + limit < total,
    }


@router.get("/conversations/{conversation_id}", dependencies=[Depends(_token_valido)])
def recuperar_conversa(
    conversation_id: str,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    if not re.fullmatch(r"[0-9a-fA-F]{32}", conversation_id):
        raise HTTPException(422, "conversation_id inválido.")
    store = get_conversation_store()
    conversation = store.get_conversation(conversation_id)
    if conversation is None:
        raise HTTPException(404, "Conversa não encontrada.")
    if conversation.get("modality") != "text":
        raise HTTPException(404, "Conversa não encontrada.")
    messages, total = store.get_messages_page(conversation_id, limit=limit, offset=offset)
    return {
        "conversation": conversation,
        "conversation_id": conversation_id,
        "messages": messages,
        "total_messages": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(messages) < total,
    }


@router.patch("/conversations/{conversation_id}", dependencies=[Depends(_token_valido)])
def renomear_conversa(conversation_id: str, req: RequisicaoRenomearConversa):
    if not re.fullmatch(r"[0-9a-fA-F]{32}", conversation_id):
        raise HTTPException(422, "conversation_id inválido.")
    _require_text_conversation(conversation_id)
    try:
        conversation = get_conversation_store().rename_conversation(conversation_id, req.title.strip())
    except ConversationNotFound as error:
        raise HTTPException(404, "Conversa não encontrada.") from error
    return {"ok": True, "conversation": conversation}


@router.post("/conversations/{conversation_id}/archive", dependencies=[Depends(_token_valido)])
def arquivar_conversa(conversation_id: str):
    if not re.fullmatch(r"[0-9a-fA-F]{32}", conversation_id):
        raise HTTPException(422, "conversation_id inválido.")
    _require_text_conversation(conversation_id)
    try:
        with _AGENT_LOCK:
            conversation = get_conversation_store().archive_conversation(conversation_id)
            _limpar_estado_agente(conversation_id)
    except ConversationNotFound as error:
        raise HTTPException(404, "Conversa não encontrada.") from error
    return {"ok": True, "conversation": conversation}


@router.delete("/conversations/{conversation_id}", dependencies=[Depends(_token_valido)])
def excluir_conversa(conversation_id: str):
    if not re.fullmatch(r"[0-9a-fA-F]{32}", conversation_id):
        raise HTTPException(422, "conversation_id inválido.")
    _require_text_conversation(conversation_id)
    with _AGENT_LOCK:
        if not get_conversation_store().delete_conversation(conversation_id):
            raise HTTPException(404, "Conversa não encontrada.")
        _limpar_estado_agente(conversation_id)
    return {"ok": True, "conversation_id": conversation_id}


# --- GET /api/ping ---
@router.get("/ping")
def ping():
    return {
        "pong": True,
        "hora": datetime.datetime.now().isoformat()
    }

# --- GET /api/status ---
@router.get("/status")
def status(request: Request):
    discovery = request.app.state.lan_discovery

    return {
        "status": "ok",
        "versao": "2.0.0",
        "hora": datetime.datetime.now().isoformat(),
        "ip_local": discovery.ipv4,
        "porta": int(request.app.state.porta),
        "mdns_service": "_aila._tcp.local.",
        "mdns_ativo": discovery.is_advertised,
    }

# --- GET /api/graph — Grafo do segundo cérebro (Cérebro Vivo) ---
@router.get("/graph")
def graph(forcar: bool = False):
    """Nós + arestas do vault Obsidian para o Cérebro Vivo da tela Início."""
    from graph import obter_grafo
    g = obter_grafo(forcar)
    return {
        "ok": True,
        "total_notas": g["total_notas"],
        "total_links": g["total_links"],
        "nodes": g["nodes"],
        "edges": g["edges"],
    }

# --- GET /api/graph/stats — Estatísticas do grafo (tela Início) ---
@router.get("/graph/stats")
def graph_stats(forcar: bool = False):
    """Resumo rápido: total de notas, conexões, tags e hubs mais conectados."""
    from graph import obter_stats
    s = obter_stats(forcar)
    return {"ok": True, **s}

# --- GET /api/projetos — Painel de Projetos (grade de cards) ---
@router.get("/projetos", dependencies=[Depends(_token_valido)])
def listar_projetos(forcar: bool = False):
    """Lista os projetos cruzando docs/planos, as duas raízes de código e o cofre.

    Somente leitura. Raiz ausente não derruba a rota: vira item em `avisos`.
    `forcar=true` ignora o cache de 60 s e relê o disco.
    """
    try:
        from projetos import obter_projetos
    except ImportError:  # roda também quando a pasta 'api' não está no sys.path
        from api.projetos import obter_projetos
    dados = obter_projetos(forcar)
    return {"ok": True, **dados}

# --- GET /api/projetos/{slug} — detalhe de um projeto (painel lateral) ---
@router.get("/projetos/{slug}", dependencies=[Depends(_token_valido)])
def detalhar_projeto(slug: str, forcar: bool = False):
    """Plano inteiro, documentos presentes/faltando e resumo do código."""
    try:
        from projetos import obter_detalhe
    except ImportError:
        from api.projetos import obter_detalhe
    detalhe = obter_detalhe(slug, forcar)
    if not detalhe:
        raise HTTPException(404, f"Projeto não encontrado: {slug}")
    return {"ok": True, **detalhe}

# --- POST /api/command (protegido) ---
@router.post("/command", dependencies=[Depends(_token_valido)])
def comando(cmd: Comando):
    if cmd.acao == "ping":
        return {"ok": True, "resposta": "pong"}

    if cmd.acao == "criar_arquivo":
        caminho = validar_caminho(cmd.caminho)
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(cmd.conteudo or "")
        return {"ok": True, "mensagem": f"Arquivo criado: {caminho}"}

    if cmd.acao == "listar_pasta":
        caminho = validar_caminho(cmd.caminho)
        return {"ok": True, "itens": os.listdir(caminho)}

    if cmd.acao == "ler_arquivo":
        caminho = validar_caminho(cmd.caminho)
        with open(caminho, "r", encoding="utf-8") as f:
            return {"ok": True, "conteudo": f.read()}

    if cmd.acao == "alterar_arquivo":
        caminho = validar_caminho(cmd.caminho)
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(cmd.conteudo or "")
        return {"ok": True, "mensagem": f"Arquivo alterado: {caminho}"}

    if cmd.acao == "deletar_arquivo":
        caminho = validar_caminho(cmd.caminho)
        os.remove(caminho)
        return {"ok": True, "mensagem": f"Arquivo deletado: {caminho}"}

    raise HTTPException(400, f"Ação desconhecida: {cmd.acao}")

def _interpretar_acao(texto) -> Optional[str]:
    """Normaliza salida corta y acepta prefijos parciales del clasificador."""
    palabras = re.findall(r"[a-z]+", str(texto or "").lower())
    continuar = any(palabra.startswith("contin") for palabra in palabras)
    encerrar = any(palabra.startswith("encerr") for palabra in palabras)
    if continuar and not encerrar:
        return "continuar"
    if encerrar and not continuar:
        return "encerrar"
    return None


def _montar_prompt_classificador_compacto(origem_contexto, resposta_atual, priorizar_contexto=False):
    """Monta classificacao curta sem system prompt, schemas ou resultados de tools."""
    from config import CLASSIFICADOR_MSGS, CLASSIFICADOR_CHARS_MSG

    if priorizar_contexto:
        instrucao = (
            "Classifique o estado da conversa com base no contexto recente e na resposta final. "
            "Continue se houver pergunta, plano ou intencao pendente; encerre quando o usuario "
            "concluiu e nao ha assunto pendente. Agradecimento pode ser cortesia. Pergunta da AILA "
            "e um sinal, mas nao supera despedida clara do usuario. Nao decida por palavras isoladas."
        )
    else:
        instrucao = (
            "Classifique se o dialogo deve continuar ou se a interacao foi concluida. "
            "Despedida ou agradecimento pode encerrar quando nao houver pedido pendente; "
            "se houver nova pergunta ou intencao pendente, continue. Nao decida por palavras isoladas."
        )
    instrucao += " Responda exclusivamente com continuar ou encerrar."

    recentes = []
    for mensagem in origem_contexto or []:
        if not isinstance(mensagem, dict) or mensagem.get("role") not in {"user", "assistant"}:
            continue
        conteudo = mensagem.get("content")
        if not isinstance(conteudo, str) or not conteudo:
            continue
        # A resposta final e sempre incluida explicitamente abaixo.
        if mensagem.get("role") == "assistant" and conteudo == resposta_atual:
            continue
        recentes.append({"role": mensagem["role"], "content": conteudo[:CLASSIFICADOR_CHARS_MSG]})
    if CLASSIFICADOR_MSGS:
        recentes = recentes[-CLASSIFICADOR_MSGS:]
    else:
        recentes = []

    return [
        {"role": "system", "content": instrucao},
        *recentes,
        {"role": "assistant", "content": str(resposta_atual or "")[:CLASSIFICADOR_CHARS_MSG]},
        {"role": "user", "content": "Classifique agora o estado da conversa. Retorne somente continuar ou encerrar."},
    ]


def decidir_acao_conversa(
    aila,
    resposta_atual: str,
    priorizar_contexto: bool = False,
    contexto_snapshot=None,
    history=None,
) -> str:
    """
    Classifica o estado da conversa. Na dúvida ou em caso de falha, retorna
    'continuar': quem encerra por inatividade é o timeout de silêncio do app.
    """
    # Mantem a regra atual dos clientes existentes. A voz continua pode delegar a decisao a LLM.
    if not priorizar_contexto and (resposta_atual or "").rstrip().endswith("?"):
        log.debug("Classificador ignorado: resposta termina em pergunta.")
        return "continuar"

    try:
        history = history or aila.history
        origem_contexto = (
            contexto_snapshot
            if contexto_snapshot is not None
            else history.contexto_para_llm()
        )
        from config import CLASSIFICADOR_PROMPT_COMPACTO
        if CLASSIFICADOR_PROMPT_COMPACTO:
            contexto = _montar_prompt_classificador_compacto(
                origem_contexto, resposta_atual, priorizar_contexto
            )
            tamanho_chars = len(json.dumps(contexto, ensure_ascii=False, default=str))
            log.debug("[Payload] classificador compacto %s chars / ~%s tokens estimados.", tamanho_chars, round(tamanho_chars / 4))
        else:
            contexto = [dict(mensagem) for mensagem in origem_contexto]
            if not contexto or contexto[0].get("role") != "system":
                contexto.insert(0, {"role": "system", "content": ""})

        if not CLASSIFICADOR_PROMPT_COMPACTO and priorizar_contexto:
            tarefa_controle = (
                "\n\nTAREFA DE CONTROLE DA CONVERSA: considere todo o contexto acima, "
                + "especialmente a mensagem mais recente do usuario e a resposta da AILA. "
                + "Decida se a conversa deve continuar ou se o usuario concluiu a interacao. "
                + "Um agradecimento pode ser apenas cortesia; encerre se o contexto indicar que "
                + "nao ha outro pedido ou assunto pendente. Se houver pergunta, plano ou intencao "
                + "pendente, continue. Uma pergunta da AILA e um sinal, mas nao sobrepoe uma "
                + "despedida clara do usuario. Nao decida por palavras isoladas. "
                + "Responda exclusivamente com continuar ou encerrar."
            )
        elif not CLASSIFICADOR_PROMPT_COMPACTO:
            tarefa_controle = (
                "\n\nTAREFA DE CONTROLE DA CONVERSA: considere todo o contexto acima, "
                + "especialmente a mensagem mais recente do usuario e sua resposta final. "
                + "Decida se o dialogo deve continuar ou se a interacao foi concluida. "
                + "Uma despedida ou agradecimento pode encerrar quando nao houver outro pedido; "
                + "se houver uma nova pergunta ou intencao pendente, continue. Nao decida por "
                + "palavras isoladas. Responda exclusivamente com continuar ou encerrar."
            )
        if not CLASSIFICADOR_PROMPT_COMPACTO:
            contexto[0]["content"] = str(contexto[0].get("content") or "") + tarefa_controle

        if not CLASSIFICADOR_PROMPT_COMPACTO and (
            contexto[-1].get("role") != "assistant"
            or contexto[-1].get("content") != resposta_atual
        ):
            contexto.append({"role": "assistant", "content": resposta_atual})
        if not CLASSIFICADOR_PROMPT_COMPACTO:
            contexto.append({
                "role": "user",
                "content": "Classifique agora o estado da conversa. Retorne somente continuar ou encerrar."
            })

        limpar_ultima_chamada_llm()
        if request_id_llm() == "-":
            with contexto_turno_llm(
                getattr(history, "turno_id", None),
                getattr(history, "iteracao_turno", None),
                "chat texto: classificacao",
            ):
                classificacao = aila.llm.chat(contexto, tools=None, max_tokens=256, temperature=0)
        else:
            classificacao = aila.llm.chat(contexto, tools=None, max_tokens=256, temperature=0)
        bruto = getattr(classificacao, "content", classificacao)
        if not str(bruto or "").strip():
            metadados = ultima_chamada_llm() or {}
            uso = metadados.get("usage")
            completion_tokens = (
                uso.get("completion_tokens")
                if isinstance(uso, dict)
                else getattr(uso, "completion_tokens", None)
            )
            finish_reason = metadados.get("finish_reason")
            log.warning(
                "Classificador retornou conteudo vazio completion_tokens=%s finish_reason=%s; usando continuar como padrao.",
                completion_tokens if completion_tokens is not None else "indisponivel",
                finish_reason if finish_reason is not None else "indisponivel",
            )
            record_warning("classificador_vazio")
            record_classifier(decision="continuar (padrao)")
            return "continuar"
        acao = _interpretar_acao(bruto)
        if acao:
            record_classifier(decision=acao)
            return acao
        log.warning("Classificador retornou formato invalido; usando continuar como padrao.")
        record_warning("classificador_invalido")
    except Exception as erro:
        log.warning("Falha ao classificar; usando continuar como padrao (%s).", type(erro).__name__)
        record_warning("falha_classificador")
    record_classifier(decision="continuar (padrao)")
    return "continuar"

# --- POST /api/chat (protegido) — Processamento de mensagens de chat ---
@router.post("/chat", dependencies=[Depends(_token_valido)])
@_medir_latencia
def chat(req: RequisicaoChat, _instrucoes_adicionais: str = None, _modality: str = "text"):
    """Recebe texto, processa um turno e devolve a resposta sem logar conteudo."""
    try:
        if not req.messages:
            raise HTTPException(400, "Nenhuma mensagem fornecida")
        ultima_msg = req.messages[-1].content if req.messages else ""
        if not ultima_msg:
            raise HTTPException(400, "Mensagem vazia")
        mensagem_usuario = req.messages[-1]
        _validar_audio_mensagem(mensagem_usuario.audio, ultima_msg)
        aila = get_aila()
        store = get_conversation_store()
        with turno_context("texto"):
            try:
                with _AGENT_LOCK:
                    conversation, history = open_conversation_history(req.conversation_id, store=store, modality=_modality)
                    primeiro_indice = len(history.messages)
                    try:
                        resposta = aila.step(
                            ultima_msg,
                            instrucoes_adicionais=_instrucoes_adicionais,
                            history=history,
                        )
                    finally:
                        _anexar_audio_mensagem(
                            history, primeiro_indice, ultima_msg, mensagem_usuario.audio
                        )
                    contexto_snapshot = history.contexto_para_llm()
                    acao = decidir_acao_conversa(
                        aila, resposta,
                        priorizar_contexto=req.continuous_voice,
                        contexto_snapshot=contexto_snapshot,
                        history=history,
                    )
                    _atualizar_titulo_inicial(store, conversation, ultima_msg)
            except Exception as step_error:
                if isinstance(step_error, HTTPException):
                    raise
                log.error("Falha no processamento do turno: %s", type(step_error).__name__)
                raise HTTPException(500, "Erro no processamento do turno.") from step_error
            update_turn(chars_gerados=len(resposta or ""))
            return {
                "resposta": resposta, "ok": True, "acao": acao,
                "conversation_id": conversation["id"],
            }
    except HTTPException:
        raise
    except Exception as error:
        log.error("Falha na rota de chat: %s", type(error).__name__)
        raise HTTPException(500, "Erro ao processar chat.") from error


@router.post("/tts", dependencies=[Depends(_token_valido)])
def gerar_audio_texto(req: RequisicaoTextoParaAudio):
    """Gera áudio de resposta AILA para um texto enviado pelo cliente Android."""
    texto = (req.text or "").strip()
    if not texto:
        raise HTTPException(400, "Texto vazio para geração de áudio.")
    try:
        from api.voice import gerar_audio_resposta
        audio = gerar_audio_resposta(texto)
        return {
            "ok": True,
            "audio_base64": base64.b64encode(audio).decode("ascii"),
            "audio_mime_type": "audio/mpeg",
        }
    except Exception as erro:
        log.error("Falha na rota de áudio: %s", type(erro).__name__)
        raise HTTPException(500, "Erro ao gerar áudio da resposta.") from erro


@router.post("/chat/stream", dependencies=[Depends(_token_valido)])
def chat_stream_eventos(req: RequisicaoChat):
    """Envia eventos SSE (passos + delta + done + acao) enquanto a resposta e gerada."""
    # _eventos_sse ja devolve um StreamingResponse completo; embrulhar de novo
    # quebrava o stream ("'StreamingResponse' object is not iterable").
    return _eventos_sse(req, com_passos=True)


_INTERVALO_PING_SSE = 10.0

_FIM_DO_STREAM = object()


def _proximo_item(gerador):
    try:
        return next(gerador)
    except StopIteration:
        return _FIM_DO_STREAM


async def _stream_em_contexto_unico(gerador):
    """Itera um gerador sincrono sempre no MESMO Context.

    O Starlette executa cada next() do gerador sincrono numa thread diferente
    (iterate_in_threadpool), com uma copia nova do contexto. Isso quebrava o
    turno_context do SSE:
    "ValueError: Token was created in a different Context".
    Rodando todos os next() dentro de um Context proprio, o turno (e o canal de
    log) sobrevive do primeiro ao ultimo evento.
    """
    import contextvars

    contexto = contextvars.copy_context()
    while True:
        chunk = await run_in_threadpool(contexto.run, _proximo_item, gerador)
        if chunk is _FIM_DO_STREAM:
            return
        yield chunk


def _eventos_sse(req: RequisicaoChat, com_passos: bool):
    """Gerador SSE parametrizado: passos (se com_passos) + delta + done + acao."""
    # Fluxo unico: passos (se com_passos) + deltas de texto + done + acao.
    if not req.messages or not req.messages[-1].content.strip():
        raise HTTPException(400, "Mensagem vazia")
    ultima_msg = req.messages[-1].content
    mensagem_usuario = req.messages[-1]
    _validar_audio_mensagem(mensagem_usuario.audio, ultima_msg)
    aila = get_aila()
    store = get_conversation_store()
    conversation = resolve_conversation(req.conversation_id, store=store)

    def sse(evento: dict) -> str:
        return "data: " + json.dumps(evento, ensure_ascii=False) + "\n\n"

    def eventos():
        texto_completo = []
        ultimo_envio = time.monotonic()
        history = None
        contexto_snapshot = None
        with turno_context("texto") as turn_state:
            try:
                yield sse({"type": "conversation", "conversation_id": conversation["id"]})
                mark_time("stream_start")
                with _AGENT_LOCK:
                    active_conversation, history = open_conversation_history(
                        conversation["id"], store=store
                    )
                    primeiro_indice = len(history.messages)
                    fluxo = (
                        aila.stream_step_eventos(ultima_msg, history=history) if com_passos
                        else aila.stream_step(ultima_msg, history=history)
                    )
                    try:
                        for item in fluxo:
                            # Heartbeat: o loop e sincrono dentro de _AGENT_LOCK, entao o
                            # ping so pode sair entre um item e outro.
                            if time.monotonic() - ultimo_envio >= _INTERVALO_PING_SSE:
                                yield sse({"type": "ping"})
                                ultimo_envio = time.monotonic()
                            if isinstance(item, dict):
                                if item.get("type") == "passo" or item.get("tipo") == "passo":
                                    item = {
                                        **item,
                                        "atividade": classificar_atividade(
                                            item.get("nome", ""),
                                            item.get("status", "executando"),
                                        ),
                                    }
                                yield sse(item)
                                ultimo_envio = time.monotonic()
                                continue
                            if "first_token" not in turn_state.get("_times", {}):
                                mark_time("first_token")
                            texto_completo.append(item)
                            yield sse({"type": "delta", "text": item})
                            ultimo_envio = time.monotonic()
                    finally:
                        _anexar_audio_mensagem(
                            history, primeiro_indice, ultima_msg, mensagem_usuario.audio
                        )
                    resposta = "".join(texto_completo)
                    contexto_snapshot = history.contexto_para_llm()
                    _atualizar_titulo_inicial(store, active_conversation, ultima_msg)
                    # done e emitido antes de calcular a acao (a UI nao espera o classificador).
                update_turn(chars_gerados=len(resposta))
                yield sse({"type": "done", "text": resposta, "conversation_id": conversation["id"]})
                acao = decidir_acao_conversa(
                    aila, resposta,
                    priorizar_contexto=req.continuous_voice,
                    contexto_snapshot=contexto_snapshot,
                    history=history,
                )
                yield sse({"type": "acao", "acao": acao})
            except GeneratorExit:
                log.debug("Cliente desconectou durante stream de texto.")
                raise
            except Exception as error:
                log.error("Falha no stream de texto: %s", type(error).__name__)
                yield "data: " + json.dumps({"type": "error", "message": str(error)}, ensure_ascii=False) + "\n\n"

    return StreamingResponse(
        _stream_em_contexto_unico(eventos()), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/voice/chat", dependencies=[Depends(_token_valido)])
@_medir_latencia
async def chat_voz(request: Request):
    """Transcreve, responde e sintetiza audio mantendo um unico contexto de log."""
    tamanho_maximo = 20 * 1024 * 1024
    tamanho_informado = request.headers.get("content-length")
    if tamanho_informado and int(tamanho_informado) > tamanho_maximo:
        raise HTTPException(413, "O audio excede o limite de 20 MB.")
    tipo_mime = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    audio = await request.body()
    if not audio:
        raise HTTPException(400, "Nenhum audio foi recebido.")
    if len(audio) > tamanho_maximo:
        raise HTTPException(413, "O audio excede o limite de 20 MB.")

    with turno_context("voz"):
        try:
            from api.voice import gerar_audio_resposta, texto_para_tela, transcrever_audio
            with Timer("STT"):
                transcricao = await run_in_threadpool(transcrever_audio, audio, tipo_mime)
            conversation_id = (
                request.headers.get("x-conversation-id")
                or request.query_params.get("conversation_id")
            )
            now = time.monotonic()
            mark_time("speech_end", now)
            mark_time("stt_ready", now)
            if not transcricao:
                raise HTTPException(422, "Nao consegui reconhecer fala nesse audio.")

            token_resumo = _SUPRIMIR_RESUMO_LATENCIA.set(True)
            try:
                resultado_chat = await run_in_threadpool(
                    chat,
                    RequisicaoChat(
                        messages=[Mensagem(role="user", content=transcricao)],
                        conversation_id=conversation_id,
                    ),
                    _instrucoes_adicionais=_ler_instrucoes_voz(),
                    _modality="voice",
                )
            finally:
                _SUPRIMIR_RESUMO_LATENCIA.reset(token_resumo)
            resposta = resultado_chat.get("resposta", "")
            resposta_tela = texto_para_tela(resposta)
            mark_time("first_token")
            update_turn(chars_gerados=len(resposta))
            audio_base64 = None
            erro_audio = None
            try:
                audio_resposta = await run_in_threadpool(gerar_audio_resposta, resposta)
                audio_base64 = base64.b64encode(audio_resposta).decode("ascii")
                from core.log import record_audio_chunk
                record_audio_chunk(len(audio_resposta))
                update_turn(chars_falados=len(resposta))
            except Exception as erro_tts:
                erro_audio = str(erro_tts)
                log.warning("Falha na sintese de audio (%s).", type(erro_tts).__name__)
                record_warning("falha_tts")

            return {
                "ok": True,
                "transcricao": transcricao,
                "resposta": resposta_tela,
                "audio_base64": audio_base64,
                "audio_mime_type": "audio/mpeg",
                "audio_erro": erro_audio,
                "acao": resultado_chat.get("acao", "continuar"),
                "conversation_id": resultado_chat.get("conversation_id"),
            }
        except HTTPException:
            raise
        except ValueError as erro:
            raise HTTPException(400, str(erro)) from erro
        except Exception as erro:
            log.error("Falha na rota de voz: %s", type(erro).__name__)
            record_warning("falha_rota_voz")
            raise HTTPException(502, "Erro ao processar o audio.") from erro


@router.post("/voice/chat/stream", dependencies=[Depends(_token_valido)])
async def chat_voz_stream(request: Request):
    """Transcreve o áudio enviado e começa texto/voz antes da LLM concluir."""
    limite = 20 * 1024 * 1024
    tamanho = request.headers.get("content-length")
    if tamanho and int(tamanho) > limite:
        raise HTTPException(413, "O áudio excede o limite de 20 MB.")
    mime = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    audio = await request.body()
    if not audio or len(audio) > limite:
        raise HTTPException(400 if not audio else 413, "Áudio ausente ou acima do limite de 20 MB.")

    from api.voice import streaming_resposta, transcrever_audio
    transcript = await run_in_threadpool(transcrever_audio, audio, mime)
    if not transcript:
        raise HTTPException(422, "Não consegui reconhecer fala nesse áudio.")

    requested_id = (
        request.headers.get("x-conversation-id")
        or request.query_params.get("conversation_id")
    )
    conversation = resolve_voice_conversation(requested_id)

    async def events():
        try:
            async for event in streaming_resposta(
                transcript, conversation_id=conversation["id"]
            ):
                yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
        except Exception as error:
            log.error("Falha no stream de voz: %s", type(error).__name__)
            yield "data: " + json.dumps({"type": "stream_error", "message": str(error)}, ensure_ascii=False) + "\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
    })
