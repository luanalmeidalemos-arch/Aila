"""Adaptadores de áudio para a interface web da AILA."""

import io
import threading
import asyncio
import concurrent.futures
import base64
import json
import os
import re
import time
import uuid
from datetime import datetime
from urllib.parse import urlencode

import numpy as np
import soundfile as sf

from core.tts import _pasta_audio, remover_tags, sintetizar
from core.log import get_logger, turno_context, mark_time, update_turn, record_warning, record_audio_chunk


_NEMOTRON_LOCK = threading.Lock()
log = get_logger("voice")


def _transcrever_wav_nemotron(audio: bytes) -> str:
    """Transcreve WAV PCM mono de 16 kHz com o modelo local."""
    try:
        samples, sample_rate = sf.read(io.BytesIO(audio), dtype="int16")
    except Exception as error:
        raise ValueError(
            "Nemotron requer WAV PCM mono de 16 kHz. N\u00e3o foi poss\u00edvel decodificar o arquivo."
        ) from error

    if sample_rate != 16000 or samples.ndim != 1:
        raise ValueError(
            "Nemotron requer WAV mono de 16 kHz; o navegador deve converter o audio antes do envio."
        )
    if samples.size == 0:
        raise ValueError("O WAV recebido nao contem amostras de audio.")

    from core.stt.nemotron import NemotronStreamingSTT

    finais = []
    # Uma unica instancia ativa por vez para limitar o uso de RAM e CPU.
    with _NEMOTRON_LOCK:
        stt = NemotronStreamingSTT(sample_rate=sample_rate)
        stt.on_final(lambda event: finais.append(event.text))
        try:
            stt.start()
            chunk_samples = int(sample_rate * 0.560)
            for start in range(0, len(samples), chunk_samples):
                chunk = np.asarray(samples[start:start + chunk_samples], dtype="<i2")
                stt.send_audio(chunk.tobytes())
            stt.stop()
        finally:
            stt.close()

    return " ".join(" ".join(texto for texto in finais if texto).split())


def transcrever_audio(audio: bytes, tipo_mime: str) -> str:
    """Transcreve localmente com Nemotron o WAV enviado pelo navegador."""
    if not audio:
        raise ValueError("O audio recebido esta vazio.")

    if tipo_mime.lower() not in ("audio/wav", "audio/x-wav"):
        raise ValueError(
            "O audio do navegador precisa ser WAV PCM mono de 16 kHz para transcricao local."
        )
    return _transcrever_wav_nemotron(audio)


def gerar_audio_resposta(texto: str) -> bytes:
    """Gera e salva um MP3 completo com a configuração atual da ElevenLabs."""
    inicio = time.perf_counter()
    try:
        audio = sintetizar(texto)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        caminho = os.path.join(_pasta_audio(), f"aila_{stamp}.mp3")
        with open(caminho, "wb") as arquivo:
            arquivo.write(audio)
    except Exception as erro:
        log.error("Falha ao gerar audio completo: %s", type(erro).__name__)
        raise
    log.debug("Audio completo gerado: %s bytes em %.1f ms.", len(audio), (time.perf_counter() - inicio) * 1000)
    return audio


def texto_para_tela(texto: str) -> str:
    """Remove tags de interpretação vocal da resposta exibida na interface."""
    return remover_tags(texto)


STREAM_SPEECH_MAX_CHARS = 240
STREAM_SPEECH_MIN_CHARS = 32
STREAM_SPEECH_MAX_WAIT_SECONDS = 0.85
TTD_KEEPALIVE_SECONDS = 8.0
class VoiceSpeechLimiter:
    """Aplica limite de caracteres sem deixar a fala terminar no meio da frase."""

    def __init__(self, max_chars: int):
        self.max_chars = max_chars
        self.spoken_chars = 0
        self.waiting_for_sentence = False
        self.truncated = False

    @staticmethod
    def _ends_sentence(text: str) -> bool:
        return re.search(r"[.!?][\"')\]]*\s*$", text.strip()) is not None

    def accept(self, prepared_text: str) -> tuple[bool, bool]:
        if self.truncated:
            return False, False
        if self.max_chars <= 0:
            return True, False

        spoken = remover_tags(prepared_text)
        self.spoken_chars += len(spoken)
        ends_sentence = self._ends_sentence(spoken)
        if self.waiting_for_sentence:
            if ends_sentence:
                self.truncated = True
                return True, True
        elif self.spoken_chars > self.max_chars:
            if ends_sentence:
                self.truncated = True
                return True, True
            self.waiting_for_sentence = True
        return True, False

    def finish(self) -> bool:
        if self.waiting_for_sentence and not self.truncated:
            self.truncated = True
            return True
        return False


def _replace_voice_history_text(history, history_start, spoken_text):
    messages = getattr(history, "messages", None)
    if not isinstance(messages, list):
        return False
    for message in reversed(messages[history_start:]):
        if isinstance(message, dict) and message.get("role") == "assistant":
            message["content"] = spoken_text
            persist = getattr(history, "persist", None)
            if callable(persist):
                persist()
            return True
    return False


def _log_voice_turn(function):
    def wrapped(transcript, *args, **kwargs):
        generation_id = kwargs.get("generation_id")
        turn_id = f"wake-{generation_id}" if generation_id is not None else None
        espera = kwargs.pop("silencio_envio_s", None)
        async def events():
            metadata = {"espera_envio_s": espera} if espera is not None else None
            with turno_context("voz", turn_id=turn_id, metadata=metadata):
                ready_at = kwargs.get("stt_completed_at")
                if ready_at is not None:
                    mark_time("speech_end", ready_at)
                    mark_time("stt_ready", ready_at)
                async for item in function(transcript, *args, **kwargs):
                    yield item
        return events()
    return wrapped


@_log_voice_turn
async def streaming_resposta(
    transcript: str,
    continuous_voice: bool = False,
    generation_id=None,
    conversation_id: str = None,
    stt_completed_at=None,
    speech_received_at=None,
):
    """Emite texto e chunks TTS em paralelo; cancelamento interrompe o consumo da LLM."""
    from config import ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID
    try:
        import router as router_module
    except ModuleNotFoundError:
        from api import router as router_module
    from core.tts import MODELO_PADRAO, SIMILARITY, _preparar_texto
    from core.llm_client import contexto_request_llm, finalidade_llm

    aila = router_module.get_aila()
    store = router_module.get_conversation_store()
    conversation = router_module.resolve_voice_conversation(conversation_id, store=store)
    loop = asyncio.get_running_loop()
    llm_events = asyncio.Queue(maxsize=32)
    output_events = asyncio.Queue(maxsize=32)
    cancel = threading.Event()
    started = time.monotonic()
    stt_completed_at = stt_completed_at or started
    speech_received_at = speech_received_at or stt_completed_at
    request_id = f"voz-{generation_id or 'http'}-{uuid.uuid4().hex[:8]}"
    full_text = []
    full_text_lock = threading.Lock()
    voice_limit_cancel = threading.Event()
    spoken_history_text = [""]
    spoken_history_lock = threading.Lock()
    metrics = {"first_llm_token": None, "llm_text_done": None}
    active_history = [None]

    def replace_history_with_spoken_text(history_start):
        if not voice_limit_cancel.is_set():
            return
        with spoken_history_lock:
            spoken_text = spoken_history_text[0]
        history = active_history[0]
        if history is not None:
            _replace_voice_history_text(history, history_start, spoken_text)

    def mark_voice_limit(spoken_text):
        with spoken_history_lock:
            spoken_history_text[0] = spoken_text
        voice_limit_cancel.set()
        cancel.set()
        with full_text_lock:
            generated_chars = len("".join(full_text))
        update_turn(chars_gerados=generated_chars, chars_falados=len(spoken_text), cortada_por_limite=True)

    def tag(event):
        event["conversation_id"] = conversation["id"]
        if generation_id is not None:
            event["generation_id"] = generation_id
        return event

    def put_from_thread(event):
        try:
            future = asyncio.run_coroutine_threadsafe(llm_events.put(event), loop)
        except RuntimeError:
            cancel.set()
            return False
        while not future.done():
            if cancel.is_set():
                future.cancel()
                return False
            try:
                future.result(timeout=0.1)
            except concurrent.futures.TimeoutError:
                continue
            except Exception:
                cancel.set()
                return False
        try:
            future.result()
            return True
        except Exception:
            cancel.set()
            return False

    def generate():
        try:
            with contexto_request_llm(request_id, "resposta final"):
                with router_module._AGENT_LOCK:
                    if cancel.is_set():
                        return
                    active_conversation, history = router_module.open_conversation_history(
                        conversation["id"], store=store, modality="voice"
                    )
                    active_history[0] = history
                    history_start = len(history.messages)
                    mark_time("stream_start")
                    with finalidade_llm("resposta final"):
                        stream = aila.stream_step(
                            transcript,
                            cancel_event=cancel,
                            instrucoes_adicionais=router_module._ler_instrucoes_voz(),
                            history=history,
                        )
                        try:
                            for fragment in stream:
                                if cancel.is_set():
                                    # Let stream_step observe cancellation and retain its partial turn.
                                    continue
                                if metrics["first_llm_token"] is None:
                                    metrics["first_llm_token"] = time.monotonic()
                                    mark_time("first_token", metrics["first_llm_token"])
                                with full_text_lock:
                                    full_text.append(fragment)
                                if not put_from_thread(("delta", fragment)) and not cancel.is_set():
                                    return
                        finally:
                            close = getattr(stream, "close", None)
                            if callable(close):
                                try:
                                    close()
                                except Exception:
                                    pass

                    if cancel.is_set():
                        replace_history_with_spoken_text(history_start)
                        return
                    with full_text_lock:
                        answer = "".join(full_text)
                    metrics["llm_text_done"] = time.monotonic()
                    update_turn(chars_gerados=len(answer), chars_falados=len(remover_tags(answer)))
                    router_module._atualizar_titulo_inicial(
                        store, active_conversation, transcript
                    )
                    if not put_from_thread(("llm_done", {"text": answer})):
                        return
                    context_snapshot = [
                        dict(message) for message in history.contexto_para_llm()
                    ]
            # The action classifier may make another provider request. Do not hold
            # the shared agent lock while it waits, so a later turn can proceed.
            if cancel.is_set():
                if voice_limit_cancel.is_set():
                    with router_module._AGENT_LOCK:
                        replace_history_with_spoken_text(history_start)
                return
            with contexto_request_llm(request_id, "decidir acao"):
                with finalidade_llm("decidir acao"):
                    action = router_module.decidir_acao_conversa(
                        aila,
                        answer,
                        priorizar_contexto=continuous_voice,
                        contexto_snapshot=context_snapshot,
                        history=history,
                    )
            if not cancel.is_set():
                put_from_thread(("done", {"text": answer, "action": action}))
            elif voice_limit_cancel.is_set():
                with router_module._AGENT_LOCK:
                    replace_history_with_spoken_text(history_start)
        except Exception as error:
            if not cancel.is_set():
                put_from_thread(("error", f"{type(error).__name__}: {error}"))

    yield tag({"type": "transcript", "text": transcript})
    if not ELEVENLABS_API_KEY or not ELEVENLABS_VOICE_ID:
        yield tag({"type": "audio_error", "message": "ElevenLabs nao esta configurado."})
        async for event in _stream_text_only(generate, llm_events, cancel, started):
            yield tag(event)
        yield tag({"type": "audio_done", "available": False})
        return

    producer = receiver = None
    tasks_started = False
    first_audio_at = None
    try:
        import websockets

        query = urlencode({
            "model_id": MODELO_PADRAO,
            "output_format": "mp3_44100_128",
            "language_code": "pt",
        })
        uri = f"wss://api.elevenlabs.io/v1/text-to-dialogue/stream-input?{query}"
        async with websockets.connect(
            uri, open_timeout=15, close_timeout=3, max_size=2**20,
            ping_interval=20, ping_timeout=20,
        ) as tts_socket:
            await tts_socket.send(json.dumps({
                "voices": [ELEVENLABS_VOICE_ID],
                "xi_api_key": ELEVENLABS_API_KEY,
                "voice_settings": {"stability": 0.5, "similarity_boost": SIMILARITY},
            }))
            producer = asyncio.create_task(_send_text_to_tts(
                tts_socket, generate, llm_events, output_events,
                ELEVENLABS_VOICE_ID, MODELO_PADRAO, _preparar_texto,
                started, cancel,
                on_limit_reached=mark_voice_limit,
            ))
            receiver = asyncio.create_task(_receive_tts_audio(
                tts_socket, output_events, cancel, generation_id, started,
            ))
            tasks_started = True
            producer_finished = receiver_finished = False
            while not (producer_finished and receiver_finished and output_events.empty()):
                try:
                    event = await asyncio.wait_for(output_events.get(), timeout=0.5)
                except asyncio.TimeoutError:
                    continue
                if event is None:
                    producer_finished = True
                    continue
                if event.get("type") == "audio_done":
                    receiver_finished = True
                    continue
                if event.get("type") == "audio_chunk" and first_audio_at is None:
                    first_audio_at = time.monotonic()
                    mark_time("first_audio", first_audio_at)
                yield tag(event)
            await asyncio.gather(producer, receiver, return_exceptions=True)
            falado = producer.result() if not producer.cancelled() else ""
            update_turn(chars_falados=len(falado))
            yield tag({"type": "audio_done", "available": first_audio_at is not None})
    except asyncio.CancelledError:
        raise
    except Exception as error:
        log.warning("TTS streaming indisponivel (%s).", type(error).__name__)
        record_warning("tts_stream_indisponivel")
        if not tasks_started:
            yield tag({
                "type": "audio_error",
                "message": "A sintese em streaming falhou; a resposta textual continua disponivel.",
            })
            async for event in _stream_text_only(generate, llm_events, cancel, started):
                yield tag(event)
            yield tag({"type": "audio_done", "available": False})
        else:
            yield tag({"type": "audio_error", "message": "A conexao de audio foi interrompida."})
            yield tag({"type": "audio_done", "available": first_audio_at is not None})
    finally:
        cancel.set()
        active_tasks = [task for task in (producer, receiver) if task is not None]
        for task in active_tasks:
            if not task.done():
                task.cancel()
        if active_tasks:
            await asyncio.gather(*active_tasks, return_exceptions=True)


async def _send_text_to_tts(socket, generate, llm_events, output_events,
                            voice_id, model, prepare, started, cancel,
                            on_limit_reached=None):
    from config import VOZ_MAX_CHARS

    task = asyncio.create_task(asyncio.to_thread(generate))
    pending = ""
    pending_since = None
    first_text = None
    sent_blocks = 0
    tts_failed = False
    last_keepalive = time.monotonic()
    limiter = VoiceSpeechLimiter(VOZ_MAX_CHARS)
    spoken_parts = []
    cutoff_finalized = False

    async def send_prepared(clean, flush=True):
        nonlocal first_text, tts_failed, sent_blocks
        if not clean or tts_failed:
            return
        if first_text is None:
            first_text = time.monotonic()
            log.debug("primeiro_bloco_tts_ms=%.1f", (first_text - started) * 1000)
        try:
            await socket.send(json.dumps({"inputs": [{"text": clean, "voice_id": voice_id}]}))
            spoken_parts.append(remover_tags(clean).strip())
            if flush:
                await socket.send(json.dumps({"flush": True}))
            sent_blocks += 1
            log.debug("bloco TTS enviado: numero=%s", sent_blocks)
        except Exception as error:
            tts_failed = True
            log.error("Falha no envio de texto ao TTS: %s", type(error).__name__)
            record_warning("falha_envio_tts")
            await output_events.put({
                "type": "audio_error",
                "message": f"Falha no envio de texto ao TTS ({type(error).__name__}).",
            })
            try:
                await socket.close()
            except Exception:
                pass

    def spoken_text():
        return " ".join(part for part in spoken_parts if part).strip()

    async def finish_cutoff(action="continuar"):
        nonlocal cutoff_finalized
        if cutoff_finalized:
            return
        cutoff_finalized = True
        spoken = spoken_text()
        cancel.set()
        if on_limit_reached is not None:
            on_limit_reached(spoken)
        if not tts_failed:
            try:
                await socket.send(json.dumps({"close_socket": True}))
            except Exception as error:
                log.warning("Falha ao finalizar TTS apos limite (%s).", type(error).__name__)
        await output_events.put({"type": "llm_done", "text": spoken})
        await output_events.put({"type": "response_done", "text": spoken, "action": action})

    async def send_chunk(chunk):
        if limiter.truncated:
            return
        clean = prepare(chunk, model)
        if not clean or tts_failed:
            return
        deve_enviar, fechar = limiter.accept(clean)
        if deve_enviar:
            await send_prepared(clean)
        if fechar and not tts_failed:
            await finish_cutoff()

    async def flush_pending(force=False):
        nonlocal pending, pending_since
        chunks, pending = _extract_speech_chunks(pending, force=force)
        for chunk in chunks:
            await send_chunk(chunk)
            if limiter.truncated:
                break
        pending_since = time.monotonic() if pending.strip() else None

    try:
        while True:
            try:
                kind, payload = await asyncio.wait_for(llm_events.get(), timeout=0.5)
            except asyncio.TimeoutError:
                now = time.monotonic()
                if pending.strip() and pending_since is not None and (
                    now - pending_since >= STREAM_SPEECH_MAX_WAIT_SECONDS
                ):
                    await flush_pending(force=True)
                    if cutoff_finalized:
                        break
                if not tts_failed and now - last_keepalive >= TTD_KEEPALIVE_SECONDS:
                    try:
                        await socket.send(json.dumps({"keep_alive": True}))
                    except Exception as error:
                        tts_failed = True
                        await output_events.put({
                            "type": "audio_error",
                            "message": f"Falha de keepalive TTS ({type(error).__name__}).",
                        })
                        try:
                            await socket.close()
                        except Exception:
                            pass
                    last_keepalive = now
                continue

            if kind == "delta":
                await output_events.put({"type": "text_delta", "text": payload})
                if not pending:
                    pending_since = time.monotonic()
                pending += payload
                await flush_pending()
                if limiter.truncated:
                    break
            elif kind == "llm_done":
                # Descarrega o texto final sem esperar a classificação posterior da ação.
                await flush_pending(force=True)
                if cutoff_finalized:
                    break
                if limiter.finish() and not tts_failed:
                    await finish_cutoff()
                    break
                await output_events.put({"type": "llm_done", "text": payload["text"]})
            elif kind == "done":
                if pending.strip():
                    clean = prepare(pending, model)
                    deve_enviar, fechar = limiter.accept(clean) if clean else (False, False)
                    if clean and deve_enviar and not tts_failed:
                        try:
                            await socket.send(json.dumps({"inputs": [{"text": clean, "voice_id": voice_id}]}))
                            spoken_parts.append(remover_tags(clean).strip())
                            sent_blocks += 1
                            log.debug("bloco TTS final enviado: numero=%s", sent_blocks)
                        except Exception as error:
                            tts_failed = True
                            await output_events.put({
                                "type": "audio_error",
                                "message": f"Falha no envio do ultimo bloco TTS ({type(error).__name__}).",
                            })
                            try:
                                await socket.close()
                            except Exception:
                                pass
                    if fechar and not tts_failed:
                        await finish_cutoff(payload.get("action", "continuar"))
                if limiter.truncated:
                    break
                if limiter.finish() and not tts_failed:
                    await finish_cutoff(payload.get("action", "continuar"))
                    break
                if not tts_failed:
                    try:
                        # O protocolo documenta que close_socket descarrega o buffer e envia is_final.
                        await socket.send(json.dumps({"close_socket": True}))
                    except Exception as error:
                        tts_failed = True
                        await output_events.put({
                            "type": "audio_error",
                            "message": f"Falha ao finalizar o TTS ({type(error).__name__}).",
                        })
                        try:
                            await socket.close()
                        except Exception:
                            pass
                await output_events.put({
                    "type": "response_done",
                    "text": payload["text"],
                    "action": payload["action"],
                })
                break
            else:
                await output_events.put({"type": "stream_error", "message": payload})
                if not tts_failed:
                    try:
                        await socket.send(json.dumps({"close_socket": True}))
                    except Exception:
                        pass
                break
            last_keepalive = time.monotonic()
        if not cutoff_finalized:
            await task
    except asyncio.CancelledError:
        cancel.set()
        task.cancel()
        raise
    except Exception as error:
        if not cancel.is_set():
            await output_events.put({
                "type": "stream_error",
                "message": f"Falha no envio de texto ao TTS: {type(error).__name__}.",
            })
    finally:
        if cancel.is_set():
            task.cancel()
        if cutoff_finalized:
            await output_events.put(None)
        else:
            try:
                await output_events.put(None)
            except asyncio.CancelledError:
                raise
    return spoken_text()


async def _receive_tts_audio(socket, output_events, cancel, generation_id=None, started=None):
    chunks = 0
    base64_bytes = 0
    audio_bytes = 0
    final_reason = "error"
    failure_details = None
    try:
        while True:
            raw = await socket.recv()
            message = json.loads(raw)
            if message.get("error"):
                failure_details = "provider_error"
                log.error("Provedor TTS retornou erro.")
                record_warning("erro_provedor_tts")
                await output_events.put({
                    "type": "audio_error",
                    "message": "ElevenLabs recusou a geracao de audio.",
                })
                final_reason = "provider_error"
                break
            if message.get("audio"):
                chunks += 1
                payload = message["audio"]
                encoded_size = len(payload)
                chunk_bytes = max(
                    0,
                    (encoded_size * 3 // 4)
                    - (2 if payload.endswith("==") else 1 if payload.endswith("=") else 0),
                )
                base64_bytes += encoded_size
                audio_bytes += chunk_bytes
                if chunks == 1 or chunks % 10 == 0:
                    elapsed = f"{time.monotonic() - started:.3f}s" if started else "n/a"
                    log.debug("audio recebido do TTS: chunk=%s bytes=%s total_chunks=%s total_bytes=%s t_ms=%s", chunks, chunk_bytes, chunks, audio_bytes, round((time.monotonic() - started) * 1000) if started else "n/a")
                record_audio_chunk(chunk_bytes)
                await output_events.put({
                    "type": "audio_chunk",
                    "data": payload,
                    "mime_type": "audio/mpeg",
                    "audio_bytes": chunk_bytes,
                })
            if message.get("is_final_audio_for_turn"):
                final_reason = "turn_audio_final"
            if message.get("is_final"):
                final_reason = "socket_final"
                break
    except asyncio.CancelledError:
        raise
    except Exception as error:
        failure_details = type(error).__name__
        log.error("Falha ao receber audio TTS: %s", failure_details)
        record_warning("falha_recebimento_tts")
        await output_events.put({
            "type": "audio_error",
            "message": f"Conexao de audio interrompida ({type(error).__name__}: {error}).",
        })
    finally:
        if not cancel.is_set():
            await output_events.put({"type": "audio_done"})
            log.debug("TTS recepcao terminou: motivo=%s chunks=%s audio_bytes=%s", final_reason, chunks, audio_bytes)


_URL_FOR_CHUNK = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>]+")
_WINDOWS_PATH_FOR_CHUNK = re.compile(r"(?i)\b[A-Z]:\\[^\s<>\"|?*]+")
_RELATIVE_PATH_FOR_CHUNK = re.compile(
    r"(?<![\w:])(?:\.\.?/)?(?:[\w.-]+/)+[\w.-]+"
)


def _protected_speech_spans(text):
    spans = []
    for pattern in (_URL_FOR_CHUNK, _WINDOWS_PATH_FOR_CHUNK, _RELATIVE_PATH_FOR_CHUNK):
        for match in pattern.finditer(text):
            end = match.end()
            while end > match.start() and text[end - 1] in ".,!?;:)":
                end -= 1
            spans.append((match.start(), end))
    return spans


def _inside_protected_span(position, spans):
    return any(start <= position < end for start, end in spans)


def _extract_speech_chunks(buffer, force=False):
    chunks = []
    while buffer.strip():
        spans = _protected_speech_spans(buffer)
        match = next((candidate for candidate in re.finditer(
            r"[.!?;:](?:[\s\"')\]]|$)", buffer
        ) if not _inside_protected_span(candidate.start(), spans)), None)
        if match:
            cut = match.end()
        elif len(buffer) > STREAM_SPEECH_MAX_CHARS:
            candidates = [
                space for space in range(min(STREAM_SPEECH_MAX_CHARS, len(buffer) - 1), -1, -1)
                if buffer[space] == " " and not _inside_protected_span(space, spans)
            ]
            cut = candidates[0] if candidates else -1
            if cut < STREAM_SPEECH_MIN_CHARS:
                break
        elif force:
            if len(buffer) <= STREAM_SPEECH_MAX_CHARS:
                cut = len(buffer)
            else:
                candidates = [
                    space for space in range(len(buffer) - 1, -1, -1)
                    if buffer[space] == " " and not _inside_protected_span(space, spans)
                ]
                cut = candidates[0] if candidates else -1
                if cut < STREAM_SPEECH_MIN_CHARS:
                    cut = len(buffer)
        else:
            break
        chunk = buffer[:cut].strip()
        if not chunk:
            break
        chunks.append(chunk)
        buffer = buffer[cut:].lstrip()
    return chunks, buffer


async def _stream_text_only(generate, llm_events, cancel, started):
    task = asyncio.create_task(asyncio.to_thread(generate))
    try:
        while True:
            kind, payload = await llm_events.get()
            if kind == "delta":
                yield {"type": "text_delta", "text": payload}
            elif kind == "llm_done":
                yield {"type": "llm_done", "text": payload["text"]}
            elif kind == "done":
                yield {"type": "response_done", "text": payload["text"], "action": payload["action"]}
                update_turn(chars_gerados=len(payload["text"]))
                break
            else:
                yield {"type": "stream_error", "message": payload}
                break
        await task
    except asyncio.CancelledError:
        cancel.set()
        task.cancel()
        raise
    finally:
        if not task.done():
            cancel.set()
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
