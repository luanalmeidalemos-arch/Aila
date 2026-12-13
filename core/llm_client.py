"""
Camada de conexão com a LLM.
Isolar isso aqui permite trocar de provider (Groq <-> OpenRouter <-> Ollama)
sem mexer no resto do agente. Controlado por PROVEDOR_LLM no .env.
"""

from openai import OpenAI, APIStatusError as OpenAIStatusError
from openai import RateLimitError as OpenAIRateLimitError
from openai import APIConnectionError as OpenAIConnectionError
from openai import BadRequestError as OpenAIBadRequestError

from groq import Groq
from groq import APIStatusError as GroqStatusError
from groq import RateLimitError as GroqRateLimitError
from groq import APIConnectionError as GroqConnectionError
from groq import BadRequestError as GroqBadRequestError

from core.sanitize_history import sanitize_messages_debug as sanitize_messages

from config import GROQ_API_KEY, OPENROUTER_API_KEY, MODEL_NAME, PROVEDOR, CHAVE_API_9ROUTER, CHAVE_DEEPSEEK, CHAVE_OPENCODE
from config import CHAVE_API_NVIDIA, MODELO_NVIDIA, NVIDIA_BASE_URL
from core.latencia import Timer
from core.log import get_logger, record_llm_call
from contextlib import contextmanager
from contextvars import ContextVar
import json
import time


_LLM_REQUEST_ID = ContextVar("aila_llm_request_id", default="-")
_LLM_PURPOSE = ContextVar("aila_llm_purpose", default="nao identificada")
_LLM_TURN_ID = ContextVar("aila_llm_turn_id", default="-")
_LLM_ITERATION = ContextVar("aila_llm_iteration", default=None)
_LAST_LLM_CALL = ContextVar("aila_last_llm_call", default=None)


@contextmanager
def contexto_request_llm(request_id: str, finalidade: str = "resposta"):
    token_id = _LLM_REQUEST_ID.set(request_id or "-")
    token_purpose = _LLM_PURPOSE.set(finalidade)
    try:
        yield
    finally:
        _LLM_PURPOSE.reset(token_purpose)
        _LLM_REQUEST_ID.reset(token_id)


@contextmanager
def finalidade_llm(finalidade: str):
    token = _LLM_PURPOSE.set(finalidade)
    try:
        yield
    finally:
        _LLM_PURPOSE.reset(token)


@contextmanager
def contexto_turno_llm(turno_id=None, iteracao=None, finalidade=None):
    tokens = []
    if turno_id is not None:
        tokens.append((_LLM_TURN_ID, _LLM_TURN_ID.set(turno_id)))
    if iteracao is not None:
        tokens.append((_LLM_ITERATION, _LLM_ITERATION.set(iteracao)))
    if finalidade is not None:
        tokens.append((_LLM_PURPOSE, _LLM_PURPOSE.set(finalidade)))
    try:
        yield
    finally:
        for variavel, token in reversed(tokens):
            variavel.reset(token)


def request_id_llm() -> str:
    return _LLM_REQUEST_ID.get()


def ultima_chamada_llm():
    return _LAST_LLM_CALL.get()


def limpar_ultima_chamada_llm():
    _LAST_LLM_CALL.set(None)


def _tags_turno_log() -> str:
    turno = _LLM_TURN_ID.get()
    iteracao = _LLM_ITERATION.get()
    if turno == "-":
        return ""
    return f"turno={turno} iteracao={iteracao if iteracao is not None else '-'} "


def _campo(objeto, nome, padrao=None):
    if isinstance(objeto, dict):
        return objeto.get(nome, padrao)
    return getattr(objeto, nome, padrao) if objeto is not None else padrao


def _formatar_usage(usage) -> str:
    if usage is None:
        return "usage indisponível"
    prompt = _campo(usage, "prompt_tokens")
    completion = _campo(usage, "completion_tokens")
    if prompt is None or completion is None:
        return "usage indisponível"
    prompt_details = _campo(usage, "prompt_tokens_details")
    completion_details = _campo(usage, "completion_tokens_details")
    reasoning = _campo(completion_details, "reasoning_tokens")
    if reasoning is None:
        reasoning = _campo(usage, "reasoning_tokens")
    hit = _campo(usage, "prompt_cache_hit_tokens")
    if hit is None:
        hit = _campo(prompt_details, "cached_tokens")
    miss = _campo(usage, "prompt_cache_miss_tokens")
    if miss is None:
        miss = _campo(prompt_details, "miss_tokens")
    fields = [
        f"prompt_tokens={prompt if prompt is not None else 'indisponível'}",
        f"completion_tokens={completion if completion is not None else 'indisponível'}",
    ]
    if reasoning is not None:
        fields.append(f"reasoning_tokens={reasoning}")
    if hit is not None:
        fields.append(f"prompt_cache_hit_tokens={hit}")
    if miss is not None:
        fields.append(f"prompt_cache_miss_tokens={miss}")
    if hit is not None and miss is not None and hit + miss > 0:
        fields.append(f"cache_hit_pct={hit / (hit + miss) * 100:.1f}")
    return " ".join(fields)


def _usage_metrics(usage):
    if usage is None:
        return None, None, None, None, None
    prompt = _campo(usage, "prompt_tokens")
    completion = _campo(usage, "completion_tokens")
    completion_details = _campo(usage, "completion_tokens_details")
    reasoning = _campo(completion_details, "reasoning_tokens")
    if reasoning is None:
        reasoning = _campo(usage, "reasoning_tokens")
    details = _campo(usage, "prompt_tokens_details")
    hit = _campo(usage, "prompt_cache_hit_tokens")
    if hit is None:
        hit = _campo(details, "cached_tokens")
    miss = _campo(usage, "prompt_cache_miss_tokens")
    if miss is None:
        miss = _campo(details, "miss_tokens")
    return prompt, completion, hit, miss, reasoning


def _chamar_com_log(metodo: str, messages: list, tools: list, chamada):
    inicio = time.perf_counter()
    response = None
    logger = get_logger("llm")
    try:
        response = chamada()
        return response
    except BaseException as error:
        logger.error("[LLM] chamada falhou: %s", type(error).__name__)
        raise
    finally:
        choices = _campo(response, "choices") or []
        try:
            choice = choices[0]
        except (IndexError, KeyError, TypeError):
            choice = None
        usage = _campo(response, "usage")
        _LAST_LLM_CALL.set({
            "usage": usage,
            "finish_reason": _campo(choice, "finish_reason"),
        })
        prompt, completion, hit, miss, reasoning = _usage_metrics(usage)
        record_llm_call(
            _LLM_PURPOSE.get(), prompt, completion, hit, miss,
            (time.perf_counter() - inicio) * 1000,
            reasoning_tokens=reasoning,
        )


class LimiteTokensError(Exception):
    """Erro amigável quando a cota/limite de tokens do provedor estoura."""
    pass


class ToolUseFailedError(Exception):
    """O modelo tentou uma tool call malformada. Recuperável via retry sem tools."""
    pass


class LLMClient:
    def __init__(self, provedor: str = PROVEDOR, model: str = MODEL_NAME):
        self.provedor = provedor.lower()
        self.model = model

        if self.provedor == "openrouter":
            if not OPENROUTER_API_KEY:
                raise ValueError(
                    "CHAVE_API_OPENROUTER não configurada. Defina no .env."
                )
            self.client = OpenAI(
                base_url="https://openrouter.ai/api/v1",
                api_key=OPENROUTER_API_KEY,
            )
        elif self.provedor == "groq":
            if not GROQ_API_KEY:
                raise ValueError("CHAVE_API_GROQ não configurada. Defina no .env.")
            self.client = Groq(api_key=GROQ_API_KEY)
            
        elif self.provedor == "9router":
            if not CHAVE_API_9ROUTER:
                raise ValueError("CHAVE_API_9ROUTER não configurada. Defina no .env.")
            self.client = OpenAI(
                base_url="http://localhost:20128/v1",
                api_key=CHAVE_API_9ROUTER,
            )
        elif self.provedor == "deepseek":
            if not CHAVE_DEEPSEEK:
                raise ValueError("CHAVE_DEEPSEEK não configurada. Defina no .env.")
            self.client = OpenAI(
                base_url="https://api.deepseek.com",
                api_key=CHAVE_DEEPSEEK,
            )

        elif self.provedor == "opencode":
            if not CHAVE_OPENCODE:
                raise ValueError("CHAVE_API_OPENCODE não configurada. Defina no .env.")
            self.client = OpenAI(
                base_url="https://opencode.ai/zen/v1",
                api_key=CHAVE_OPENCODE,
            )
        elif self.provedor == "nvidia":
            if not CHAVE_API_NVIDIA:
                raise ValueError("CHAVE_API_NVIDIA não configurada. Defina no .env.")
            self.client = OpenAI(
                base_url=NVIDIA_BASE_URL,
                api_key=CHAVE_API_NVIDIA,
            )
            if MODELO_NVIDIA:
                self.model = MODELO_NVIDIA
        else:
            raise ValueError(f"Provedor desconhecido: {provedor}")

    def chat(self, messages: list, tools: list = None, *, max_tokens: int = 8192, temperature=None):
        """
        Envia mensagens pra LLM. Se `tools` for passado, habilita tool calling.
        Retorna o objeto de resposta completo (mensagem + possíveis tool_calls).
        """
        import json

        messages = sanitize_messages(messages)
        
        mensagens_json = json.dumps(
            messages,
            ensure_ascii=False,
            default=str
        )

        tools_json = json.dumps(
            tools or [],
            ensure_ascii=False,
            default=str
        )
        
        LIMITE_TOOLS_CHARS = 15000  # ajuste conforme necessidade

        if len(tools_json) > LIMITE_TOOLS_CHARS:
            get_logger("llm").warning(
                "Lista de schemas excedeu 15000 chars (%s chars; ~%s tokens).",
                len(tools_json), len(tools_json) // 4,
            )
        get_logger("llm").debug(
            "[Payload] contexto~%s tokens tools~%s tokens total~%s tokens",
            len(mensagens_json) // 4, len(tools_json) // 4,
            (len(mensagens_json) + len(tools_json)) // 4,
        )
        kwargs = {"model": self.model, "messages": messages, "max_tokens": max_tokens}
        if temperature is not None:
            kwargs["temperature"] = temperature
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        try:
            with Timer("LLM"):
                response = _chamar_com_log(
                    "chat", messages, tools,
                    lambda: self.client.chat.completions.create(**kwargs),
                )
        except (GroqRateLimitError, OpenAIRateLimitError) as e:
            raise LimiteTokensError(
                "⚠️  Limite de requisições estourado. Aguarde um pouco e "
                "tente de novo."
            ) from e
        except (GroqBadRequestError, OpenAIBadRequestError) as e:
            body = getattr(e, "body", None) or {}
            error_info = body.get("error") or {} if isinstance(body, dict) else {}
            code = error_info.get("code")
            if code == "tool_use_failed":
                raise ToolUseFailedError(str(error_info.get("failed_generation", "")))
            raise LimiteTokensError(f"⚠️  Requisição inválida rejeitada: {e}") from e
        except (GroqStatusError, OpenAIStatusError) as e:
            if e.status_code in (402, 429):
                raise LimiteTokensError(
                    f"⚠️  Cota/créditos esgotados (erro {e.status_code}). "
                    "Verifique seu uso no painel do provedor."
                ) from e
            raise
        except (GroqConnectionError, OpenAIConnectionError) as e:
            raise LimiteTokensError(
                "⚠️  Não foi possível conectar à API. Verifique sua internet "
                "ou se o serviço está fora do ar."
            ) from e

        if not getattr(response, "choices", None):
            # Alguns modelos gratuitos do OpenRouter devolvem 200 OK mas
            # sem 'choices' quando a tool call falha internamente, em vez
            # de um erro HTTP como a Groq faz. Trata isso como uma tool
            # call malformada — o agent.py já sabe fazer retry sem tools.
            detalhe = getattr(response, "error", None) or "resposta vazia da API"
            raise ToolUseFailedError(str(detalhe))
        
        return response.choices[0].message

    def chat_stream(self, messages: list, tools: list = None, *, max_tokens: int = 8192):
        """Abre um stream de chat mantendo os mesmos parâmetros e ferramentas."""
        messages = sanitize_messages(messages)
        kwargs = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        purpose = _LLM_PURPOSE.get()
        mensagens_json = json.dumps(messages, ensure_ascii=False, default=str)
        tools_json = json.dumps(tools or [], ensure_ascii=False, default=str)
        tokens = (len(mensagens_json) + len(tools_json)) // 4
        inicio = time.perf_counter()
        try:
            stream = self.client.chat.completions.create(**kwargs)
        except BaseException as error:
            record_llm_call(purpose, None, None, None, None, (time.perf_counter() - inicio) * 1000)
            get_logger("llm").error("[LLM] stream falhou: %s", type(error).__name__)
            raise
        def monitorar_stream():
            usage = None
            stream_error = None
            try:
                for chunk in stream:
                    chunk_usage = _campo(chunk, "usage")
                    if chunk_usage is not None:
                        usage = chunk_usage
                    yield chunk
            except Exception as error:
                stream_error = error
                raise
            finally:
                prompt, completion, hit, miss, reasoning = _usage_metrics(usage)
                record_llm_call(
                    purpose, prompt, completion, hit, miss,
                    (time.perf_counter() - inicio) * 1000,
                    reasoning_tokens=reasoning,
                )
                if stream_error is not None:
                    get_logger("llm").error("[LLM] stream falhou: %s", type(stream_error).__name__)

        return monitorar_stream()
