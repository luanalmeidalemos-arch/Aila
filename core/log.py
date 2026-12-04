"""Logging centralizado, correlacionado por turno e sem conte?do sens?vel."""
from __future__ import annotations

import contextvars
import json
import logging
import os
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

_CHANNEL = contextvars.ContextVar("aila_log_channel", default="sistema")
_TURN_ID = contextvars.ContextVar("aila_turn_id", default="-")
_TURN_STATE = contextvars.ContextVar("aila_turn_state", default=None)
_AGENT_STATE = contextvars.ContextVar("aila_agent_state", default=None)
_CONFIG_LOCK = threading.RLock()
_JSONL_LOCK = threading.Lock()
_TURN_REGISTRY = {}
_CONFIGURED = False


def _config():
    # config.py carrega .env antes de expor as opcoes da aplicacao.
    try:
        import config
        root = Path(config.__file__).resolve().parent
        return {
            "root": root,
            "level": os.environ.get("AILA_LOG_NIVEL", "info").strip().lower(),
            "console": os.environ.get("AILA_LOG_CONSOLE", "conversa").strip().lower(),
            "directory": os.environ.get("AILA_LOG_DIR", "logs").strip(),
            "max_mb": max(1, int(os.environ.get("AILA_LOG_MAX_MB", "5"))),
            "backups": max(0, int(os.environ.get("AILA_LOG_BACKUPS", "5"))),
        }
    except Exception:
        return {"root": Path.cwd(), "level": "info", "console": "resumo", "directory": "logs", "max_mb": 5, "backups": 5}


class _ContextFilter(logging.Filter):
    def filter(self, record):
        record.aila_channel = getattr(record, "aila_channel", None) or _CHANNEL.get()
        record.aila_turn = getattr(record, "aila_turn", None) or _TURN_ID.get()
        record.console_visible = bool(getattr(record, "console_visible", False))
        record.console_kind = getattr(record, "console_kind", None)
        record.console_line = getattr(record, "console_line", None)
        return True


class _AilaFormatter(logging.Formatter):
    def formatTime(self, record, datefmt=None):
        stamp = datetime.fromtimestamp(record.created).astimezone()
        return stamp.strftime("%H:%M:%S.") + f"{int(record.msecs):03d}"


try:
    from colorama import Fore, Style
    try:
        from colorama import just_fix_windows_console
        just_fix_windows_console()
    except Exception:
        pass
except Exception:  # colorama ausente: console sem cor, texto normal
    class Style:
        DIM = ""
        BRIGHT = ""
        RESET_ALL = ""

    class Fore:
        CYAN = ""
        BLUE = ""


def _dim(text):
    return f"{Style.DIM}{text}{Style.RESET_ALL}"


def _cyan(text):
    return f"{Fore.CYAN}{text}{Style.RESET_ALL}"


class _ConsoleFormatter(_AilaFormatter):
    """Console em tres modos (AILA_LOG_CONSOLE):
    - conversa (padrao): so o fluxo essencial, em linhas curtas e legiveis.
    - resumo: formato tecnico, apenas o que tem console_visible.
    - completo: formato tecnico de tudo.
    """

    def __init__(self, fmt, mode="conversa"):
        super().__init__(fmt)
        self.mode = mode

    def format(self, record):
        if self.mode == "conversa":
            line = getattr(record, "console_line", None)
            if line:
                return line
        return super().format(record)


class _ConsoleFilter(logging.Filter):
    def __init__(self, mode):
        super().__init__()
        self.mode = mode

    def filter(self, record):
        if record.levelno >= logging.WARNING:
            return True
        if record.levelno < logging.INFO:
            return False
        if self.mode == "completo":
            return True
        if self.mode == "conversa" and record.console_kind in ("tool", "llm", "turno"):
            return True
        return record.console_visible


class _UvicornGraphAccessFilter(logging.Filter):
    """Oculta apenas GET /api/graph bem-sucedido; respostas de erro permanecem."""
    def filter(self, record):
        args = record.args if isinstance(record.args, tuple) else ()
        if len(args) >= 5 and str(args[1]).upper() == "GET":
            path = str(args[2]).split("?", 1)[0]
            try:
                status = int(str(args[4]).split()[0])
            except (ValueError, IndexError):
                status = 0
            if path == "/api/graph" and status < 400:
                return False
        return True


def silence_uvicorn_access_info():
    """Filtra o access log de GET /api/graph, mantendo erros HTTP e demais rotas."""
    logger = logging.getLogger("uvicorn.access")
    logger.setLevel(min(logger.level or logging.INFO, logging.INFO))
    logger.filters[:] = [f for f in logger.filters if not isinstance(f, _UvicornGraphAccessFilter)]
    logger.addFilter(_UvicornGraphAccessFilter())


def configure_logging(force=False):
    global _CONFIGURED
    with _CONFIG_LOCK:
        if _CONFIGURED and not force:
            return
        opts = _config()
        directory = Path(opts["directory"])
        if not directory.is_absolute():
            directory = opts["root"] / directory
        directory.mkdir(parents=True, exist_ok=True)
        logger = logging.getLogger("aila")
        for old_handler in logger.handlers[:]:
            logger.removeHandler(old_handler)
            try:
                old_handler.close()
            except Exception:
                pass
        logger.setLevel(logging.DEBUG if opts["level"] == "debug" else logging.INFO)
        logger.propagate = False
        formatter = _AilaFormatter("%(asctime)s %(levelname)s [%(aila_channel)s turno=%(aila_turn)s] %(message)s")
        context_filter = _ContextFilter()

        console = logging.StreamHandler()
        console.setLevel(logging.INFO)
        console.addFilter(context_filter)
        console.addFilter(_ConsoleFilter(opts["console"]))
        console.setFormatter(_ConsoleFormatter(formatter._fmt, opts["console"]))
        logger.addHandler(console)

        file_handler = RotatingFileHandler(
            directory / "aila.log",
            maxBytes=opts["max_mb"] * 1024 * 1024,
            backupCount=opts["backups"],
            encoding="utf-8",
        )
        file_handler.setLevel(logging.INFO)
        file_handler.addFilter(context_filter)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

        if opts["level"] == "debug":
            debug_handler = RotatingFileHandler(
                directory / "debug.log",
                maxBytes=opts["max_mb"] * 1024 * 1024,
                backupCount=opts["backups"],
                encoding="utf-8",
            )
            debug_handler.setLevel(logging.DEBUG)
            debug_handler.addFilter(context_filter)
            debug_handler.setFormatter(formatter)
            logger.addHandler(debug_handler)
        _CONFIGURED = True


def get_logger(name="app"):
    configure_logging()
    return logging.getLogger("aila." + str(name).strip("."))


def current_turn_id():
    return _TURN_ID.get()


def current_channel():
    return _CHANNEL.get()

@contextmanager
def agent_context(agent_name, task=None):
    """Registra métricas isoladas do agente ativo, inclusive em chamadas aninhadas."""
    state = {
        "agente": str(agent_name),
        "tarefa": preview(task, 200),
        "inicio": time.monotonic(),
        "chamadas_llm": [],
        "tools": [],
        "status": "em_execucao",
    }

    token = _AGENT_STATE.set(state)
    logger = get_logger("agents")

    logger.info(
        "[AGENTE] início nome=%s tarefa=%s",
        state["agente"], state["tarefa"],
    )

    try:
        yield state
    except Exception:
        state["status"] = "erro"
        raise
    finally:
        state["duracao_ms"] = round(
            (time.monotonic() - state["inicio"]) * 1000, 1
        )

        chamadas = state["chamadas_llm"]
        tools = state["tools"]

        state["prompt_tokens"] = sum(c.get("prompt_tokens") or 0 for c in chamadas)
        state["completion_tokens"] = sum(c.get("completion_tokens") or 0 for c in chamadas)
        state["reasoning_tokens"] = sum(c.get("reasoning_tokens") or 0 for c in chamadas)
        state["cache_hit"] = sum(c.get("cache_hit") or 0 for c in chamadas)
        state["cache_miss"] = sum(c.get("cache_miss") or 0 for c in chamadas)
        state["total_llm"] = len(chamadas)
        state["total_tools"] = len(tools)
        state["tools_nomes"] = [t["nome"] for t in tools]

        if state["status"] == "em_execucao":
            state["status"] = "concluido"

        turn = _TURN_STATE.get()
        if turn is not None:
            turn.setdefault("agentes", []).append({
                k: v for k, v in state.items() if k != "inicio"
            })

        logger.info(
            "[AGENTE] fim nome=%s status=%s duracao=%.1fs llm=%d "
            "prompt=%d completion=%d reasoning=%d cache_hit=%d "
            "cache_miss=%d tools=%d lista=%s",
            state["agente"], state["status"],
            state["duracao_ms"] / 1000,
            state["total_llm"], state["prompt_tokens"],
            state["completion_tokens"], state["reasoning_tokens"],
            state["cache_hit"], state["cache_miss"],
            state["total_tools"], ",".join(state["tools_nomes"]) or "nenhuma",
        )

        _AGENT_STATE.reset(token)


def preview(text, limit=40):
    """Texto curto para DEBUG, nunca mais que 40 caracteres por padrao."""
    value = " ".join(str(text or "").split())
    limit = max(0, min(40, int(limit)))
    return value[:limit]


def _new_turn_state(channel, turn_id, metadata=None):
    now = time.monotonic()
    state = {
        "ts": datetime.now().astimezone().isoformat(timespec="milliseconds"),
        "turno": str(turn_id), "canal": channel, "prompt_versao": "original",
        "_times": {"turn_start": now}, "_speech_end_monotonic": None,
        "fim_fala->stt_pronto_ms": None, "stt_pronto->inicio_stream_ms": None,
        "inicio_stream->primeiro_token_ms": None, "primeiro_token->primeiro_audio_ms": None,
        "total_ate_primeiro_audio_ms": None, "espera_envio_s": None,
        "chamadas_llm": [], "tools": [],"agentes": [],
        "chars_gerados": 0, "chars_falados": 0, "cortada_por_limite": False,
        "classificador": {"decisao": None, "tokens": None},
        "barge_in": {"contagem": 0, "motivos": []},
        "tts": {"chunks": 0, "bytes": 0, "backpressure_max": 0}, "avisos": [],
    }
    try:
        from config import PROMPT_VERSAO
        state["prompt_versao"] = PROMPT_VERSAO
    except Exception:
        pass
    if metadata:
        state.update(metadata)
    with _JSONL_LOCK:
        _TURN_REGISTRY[str(turn_id)] = state
    return state


def update_turn(**fields):
    state = _TURN_STATE.get()
    if state is not None:
        state.update(fields)


def mark_time(name, at=None):
    state = _TURN_STATE.get()
    if state is None:
        return
    value = time.monotonic() if at is None else float(at)
    times = state.setdefault("_times", {})
    times[name] = value
    if name == "speech_end":
        state["_speech_end_monotonic"] = value
    if name == "stt_ready" and "speech_end" in times:
        state["fim_fala->stt_pronto_ms"] = max(0.0, (value-times["speech_end"])*1000)
    if name == "stream_start" and "stt_ready" in times:
        state["stt_pronto->inicio_stream_ms"] = max(0.0, (value-times["stt_ready"])*1000)
    if name == "first_token" and "stream_start" in times:
        state["inicio_stream->primeiro_token_ms"] = max(0.0, (value-times["stream_start"])*1000)
    if name == "first_audio":
        if "first_token" in times:
            state["primeiro_token->primeiro_audio_ms"] = max(0.0, (value-times["first_token"])*1000)
        start = times.get("speech_end", times.get("turn_start"))
        state["total_ate_primeiro_audio_ms"] = max(0.0, (value-start)*1000)


def record_llm_call(finalidade, prompt_tokens=None, completion_tokens=None, cache_hit=None, cache_miss=None, duracao_ms=None, reasoning_tokens=None):
    state = _TURN_STATE.get()
    call = {
        "finalidade": str(finalidade or "nao_identificada"),
        "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
        "reasoning_tokens": reasoning_tokens,
        "cache_hit": cache_hit, "cache_miss": cache_miss,
        "duracao_ms": round(float(duracao_ms), 1) if duracao_ms is not None else None,
    }
    agent = _AGENT_STATE.get()
    if agent is not None:
        agent["chamadas_llm"].append(call.copy())
    if state is not None:
        state["chamadas_llm"].append(call)
        if "classif" in call["finalidade"].lower() or "decidir acao" in call["finalidade"].lower():
            state["classificador"]["tokens"] = completion_tokens
    logger = get_logger("llm")
    cache_pct = "indisponivel"
    if cache_hit is not None and cache_miss is not None and cache_hit + cache_miss:
        cache_pct = f"{100*cache_hit/(cache_hit+cache_miss):.1f}%"
    prompt = prompt_tokens if prompt_tokens is not None else "indisponivel"
    completion = completion_tokens if completion_tokens is not None else "indisponivel"
    duration = f"{float(duracao_ms):.1f}" if duracao_ms is not None else "indisponivel"
    usage_status = "" if prompt_tokens is not None and completion_tokens is not None else " usage=indisponivel"
    cache_fields = ""
    if cache_hit is not None:
        cache_fields += f" prompt_cache_hit_tokens={cache_hit}"
    if cache_miss is not None:
        cache_fields += f" prompt_cache_miss_tokens={cache_miss}"
    reasoning_field = f" reasoning_tokens={reasoning_tokens}" if reasoning_tokens is not None else ""
    logger.info(
        "[LLM] finalidade=%s prompt_tokens=%s completion_tokens=%s%s%s cache_hit_pct=%s duracao_ms=%s%s",
        call["finalidade"], prompt, completion, cache_fields, reasoning_field, cache_pct, duration, usage_status,
        extra={
            "console_visible": True,
            "console_kind": "llm",
            "console_line": _linha_llm(duracao_ms, prompt_tokens, completion_tokens),
        },
    )


def record_tool(name, duracao_ms):
    state = _TURN_STATE.get()
    agent = _AGENT_STATE.get()
    duracao = round(float(duracao_ms), 1) if duracao_ms is not None else None

    if state is not None:
        state["tools"].append({"nome": str(name), "duracao_ms": duracao})

    if agent is not None:
        agent["tools"].append({
            "nome": str(name),
            "duracao_ms": duracao,
        })
    try:
        get_logger("tool").info(
            "tool_concluida nome=%s duracao_ms=%s", name, duracao,
            extra={
                "console_visible": True,
                "console_kind": "tool",
                "console_line": _linha_tool(name, duracao),
            },
        )
    except Exception:
        # Console nunca derruba o turno.
        pass


def record_classifier(decision=None, tokens=None):
    state = _TURN_STATE.get()
    if state is not None:
        if decision is not None:
            state["classificador"]["decisao"] = str(decision)
        if tokens is not None:
            state["classificador"]["tokens"] = int(tokens)


def record_warning(message):
    state = _TURN_STATE.get()
    if state is not None:
        state["avisos"].append(str(message)[:300])


def record_barge_in(reason, turn_id=None):
    state = _TURN_STATE.get()
    if state is None and turn_id is not None:
        state = _TURN_REGISTRY.get(str(turn_id))
    if state is not None:
        state["barge_in"]["contagem"] += 1
        state["barge_in"]["motivos"].append(str(reason))


def record_audio_chunk(byte_count):
    state = _TURN_STATE.get()
    if state is not None:
        state["tts"]["chunks"] += 1
        state["tts"]["bytes"] += max(0, int(byte_count or 0))
        mark_time("first_audio") if state["tts"]["chunks"] == 1 else None


def set_backpressure(outstanding, turn_id=None):
    state = _TURN_STATE.get() or (_TURN_REGISTRY.get(str(turn_id)) if turn_id is not None else None)
    if state is not None:
        state["tts"]["backpressure_max"] = max(state["tts"]["backpressure_max"], int(outstanding or 0))


def _fmt_tokens(n):
    if n is None:
        return "? tok"
    n = int(n)
    if n >= 1000000:
        return f"{n/1000000:.1f}M tok"
    if n >= 1000:
        return f"{n/1000:.0f}k tok"
    return f"{n} tok"


def _linha_tool(nome, duracao_ms):
    nome = str(nome)
    if len(nome) > 32:
        nome = nome[:31] + "\u2026"
    ms = "-" if duracao_ms is None else (f"{float(duracao_ms):.0f}ms" if float(duracao_ms) < 1000 else f"{float(duracao_ms)/1000:.1f}s")
    return _dim(f"  \u2699 {nome:<33}{ms:>7}")


def _linha_llm(duracao_ms=None, prompt_tokens=None, completion_tokens=None):
    partes = []
    if duracao_ms is not None:
        partes.append(f"{float(duracao_ms)/1000:.1f}s")
    total = (prompt_tokens or 0) + (completion_tokens or 0)
    if total:
        partes.append(_fmt_tokens(total))
    return _dim("  \u2039 LLM " + " \u00b7 ".join(partes) + " \u203a")


def _summary_conversa(state):
    times = state.get("_times") or {}
    inicio = times.get("turn_start")
    duracao = (time.monotonic() - inicio) if inicio else 0.0
    chamadas = state.get("chamadas_llm") or []
    tokens = sum((c.get("prompt_tokens") or 0) + (c.get("completion_tokens") or 0) for c in chamadas)
    hit = sum(c.get("cache_hit") or 0 for c in chamadas)
    miss = sum(c.get("cache_miss") or 0 for c in chamadas)
    tools = state.get("tools") or []
    partes = [f"{duracao:.1f}s", f"{len(chamadas)} LLM"]
    if tokens:
        partes.append(_fmt_tokens(tokens))
    if hit and (hit + miss):
        partes.append(f"cache {100*hit/(hit+miss):.0f}%")
    partes.append(f"{len(tools)} tool" + ("s" if len(tools) != 1 else ""))
    return f"\n{_cyan('  ' + chr(0x2500)*54)}\n" + _dim("  \u23f1 " + " \u00b7 ".join(partes))


def _summary(state):
    calls = state["chamadas_llm"]
    prompt_total = sum(c.get("prompt_tokens") or 0 for c in calls)
    llm_text = f"{len(calls)}x{prompt_total/1000:.1f}k tok" if calls else "0x0 tok"
    cache_hits = sum(c.get("cache_hit") or 0 for c in calls)
    cache_misses = sum(c.get("cache_miss") or 0 for c in calls)
    if cache_hits + cache_misses:
        llm_text += f" (cache {cache_hits/(cache_hits+cache_misses)*100:.0f}%)"
    classifier = state["classificador"]
    class_text = f" + classificador {classifier['tokens']/1000:.1f}k" if classifier.get("tokens") is not None else ""
    tools = ",".join(dict.fromkeys(t["nome"] for t in state["tools"])) or "nenhuma"
    decision = classifier.get("decisao") or "-"
    tts = state["tts"]
    return (
        f"resumo | {state['prompt_versao']} | "
        f"1o audio em {_secs(state.get('total_ate_primeiro_audio_ms'))} | "
        f"espera envio {_secs(state.get('espera_envio_s') * 1000) if state.get('espera_envio_s') is not None else '-'} | "
        f"LLM {llm_text}{class_text} | tools: {tools} | "
        f"resposta {state['chars_gerados']} chars (falados {state['chars_falados']}) | "
        f"decisao: {decision} | barge-in {state['barge_in']['contagem']} | "
        f"TTS {tts['chunks']} chunks {tts['bytes']/1024:.0f}KB"
    )


def _secs(value):
    return "-" if value is None else f"{value/1000:.1f}s"


def _write_jsonl(state):
    try:
        opts = _config()
        directory = Path(opts["directory"])
        if not directory.is_absolute():
            directory = opts["root"] / directory
        directory.mkdir(parents=True, exist_ok=True)
        output = {k: v for k, v in state.items() if not k.startswith("_")}
        with _JSONL_LOCK, (directory / "turnos.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(output, ensure_ascii=False, separators=(",", ":"), default=str) + "\n")
    except Exception:
        # Telemetria nao deve interromper a conversa.
        return


def finish_turn(**fields):
    state = _TURN_STATE.get()
    if state is None or state.get("_finished"):
        return
    state.update(fields)
    state["_finished"] = True
    state["chars_falados"] = int(state.get("chars_falados") or 0)
    state.pop("_finished", None)
    get_logger("turno").info(
        _summary(state),
        extra={
            "console_visible": True,
            "console_kind": "turno",
            "console_line": _summary_conversa(state),
        },
    )
    _write_jsonl(state)
    with _JSONL_LOCK:
        _TURN_REGISTRY.pop(str(state.get("turno")), None)


@contextmanager
def turno_context(channel="texto", turn_id=None, metadata=None):
    existing = _TURN_STATE.get()
    if existing is not None:
        yield existing
        return
    turn_id = str(turn_id or uuid.uuid4().hex[:8])
    state = _new_turn_state(channel, turn_id, metadata)
    token_state = _TURN_STATE.set(state)
    token_id = _TURN_ID.set(turn_id)
    token_channel = _CHANNEL.set(channel)
    try:
        yield state
    finally:
        finish_turn()
        _CHANNEL.reset(token_channel)
        _TURN_ID.reset(token_id)
        _TURN_STATE.reset(token_state)


def set_turn_id(turn_id, channel=None):
    """Define correlacao local quando a chamada atravessa callback/thread existente."""
    if turn_id is not None:
        _TURN_ID.set(str(turn_id))
    if channel:
        _CHANNEL.set(channel)


def bind_current_turn(turn_id=None, channel=None):
    state = _TURN_STATE.get()
    if state is not None:
        if turn_id is not None:
            state["turno"] = str(turn_id)
            _TURN_ID.set(str(turn_id))
        if channel:
            state["canal"] = channel
            _CHANNEL.set(channel)
        return state
    return None


configure_logging()
