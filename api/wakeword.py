"""Sessão WebSocket de wake word e STT local para o modo mãos livres."""

from __future__ import annotations

import asyncio
import array
import collections
import math
import sys
import json
import logging
import os
import re
import time
import unicodedata

from fastapi import HTTPException, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from core.log import get_logger, record_barge_in, set_backpressure
from config import (
    VOZ_SILENCIO_ADAPTATIVO, VOZ_SILENCIO_CURTO_S, VOZ_SILENCIO_ENVIO_S,
)

class _WakewordAdapter(logging.LoggerAdapter):
    def info(self, msg, *args, **kwargs):
        extra = dict(kwargs.get("extra") or {})
        extra["console_visible"] = True
        kwargs["extra"] = extra
        return super().info(msg, *args, **kwargs)

    def process(self, msg, kwargs):
        extra = dict(kwargs.get("extra") or {})
        extra.setdefault("aila_channel", "voz")
        match = re.match(r"\[Voz stream ([^]]+)\]\s*", str(msg))
        if match:
            extra.setdefault("aila_turn", f"wake-{match.group(1)}")
            msg = str(msg)[match.end():]
        else:
            extra.setdefault("aila_turn", "-")
        if kwargs.get("levelno") == logging.INFO:
            extra["console_visible"] = True
        kwargs["extra"] = extra
        return msg, kwargs

_log = _WakewordAdapter(get_logger("wakeword"), {})


SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280
FRAME_BYTES = FRAME_SAMPLES * 2



def _env_float(nome: str, padrao: float) -> float:
    """Le um float do ambiente, caindo no padrao em caso de valor invalido."""
    try:
        return float(os.environ.get(nome, padrao))
    except (TypeError, ValueError):
        return padrao


def _env_int(nome: str, padrao: int) -> int:
    """Le um int do ambiente, caindo no padrao em caso de valor invalido."""
    try:
        return int(os.environ.get(nome, padrao))
    except (TypeError, ValueError):
        return padrao


# Sensibilidade do wake word. Limiar mais alto e mais quadros consecutivos =
# menos disparo por ruido de fundo (TV, conversa, ventilador).
WAKE_THRESHOLD = min(0.99, max(0.05, _env_float("WAKE_THRESHOLD", 0.45)))
WAKE_MIN_DBFS = _env_float("WAKE_MIN_DBFS", -60.0)
WAKE_CONSECUTIVE_FRAMES = max(1, _env_int("WAKE_CONSECUTIVE_FRAMES", 2))
WAKE_COOLDOWN_SECONDS = 1.5
SEND_AFTER_SILENCE_SECONDS = VOZ_SILENCIO_ENVIO_S


def _espera_envio(transcricao, adaptativo=None, curto_s=None, normal_s=None):
    """Seleciona a espera por pontuacao final, preservando o padrao se desligado."""
    adaptativo = VOZ_SILENCIO_ADAPTATIVO if adaptativo is None else bool(adaptativo)
    curto_s = VOZ_SILENCIO_CURTO_S if curto_s is None else float(curto_s)
    normal_s = SEND_AFTER_SILENCE_SECONDS if normal_s is None else float(normal_s)
    if adaptativo and str(transcricao or "").rstrip().endswith(("?", ".", "!")):
        return curto_s
    return normal_s
COMMAND_IDLE_TIMEOUT_SECONDS = 10.0
CONTINUE_IDLE_TIMEOUT_SECONDS = 15.0
_SESSION_LOCK = asyncio.Lock()


async def _send_state(websocket: WebSocket, state: str, message: str) -> None:
    await websocket.send_json({"type": "state", "state": state, "message": message})


def _is_filler_only(text: str) -> bool:
    letters = "".join(
        character
        for character in unicodedata.normalize("NFD", text.lower())
        if character.isalpha() and not unicodedata.combining(character)
    )
    return not letters or re.fullmatch(
        r"h?m+|h+u+m+|h+a+|a+h+|e+h+|e+|u+h+m*|a+h+|aham|uhum",
        letters,
    ) is not None


BARGE_IN_THRESHOLD_DBFS = -42.0
VOICE_START_METRIC_THRESHOLD_DBFS = -55.0  # métrica apenas; não participa do VAD nem do barge-in
BARGE_IN_CONSECUTIVE_FRAMES = 3
BARGE_IN_PREROLL_FRAMES = 8
BARGE_IN_SPEECH_MAX_FRAMES = 64
BARGE_IN_QUIET_FRAMES = 8
BARGE_IN_RETRY_COOLDOWN_SECONDS = 1.0
BARGE_SINGLE_WORD_COMMANDS = {"para", "pare", "cancela", "cancelar", "chega", "silencio"}
AUDIO_ACK_WINDOW = 8


def _rms_dbfs(pcm16: bytes) -> float:
    samples = array.array("h")
    samples.frombytes(pcm16)
    if sys.byteorder != "little":
        samples.byteswap()
    if not samples:
        return -120.0
    mean_square = sum(sample * sample for sample in samples) / len(samples)
    rms = math.sqrt(mean_square) / 32768.0
    return 20.0 * math.log10(max(rms, 1e-8))


def _normalize_vad_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    unaccented = "".join(character for character in decomposed if not unicodedata.combining(character))
    return " ".join(re.findall(r"[a-z0-9]+", unaccented))


def _is_confirmed_barge_speech(
    transcript: str,
    assistant_text: str,
    *,
    allow_short_partial: bool = False,
) -> tuple[bool, str]:
    """Accept recognizable user speech while rejecting phrases already spoken by AILA."""
    words = _normalize_vad_text(transcript).split()
    if not words:
        return False, "empty"
    phrase = " ".join(words)
    assistant_words = _normalize_vad_text(assistant_text).split()
    width = len(words)
    if width and any(assistant_words[i:i + width] == words for i in range(len(assistant_words) - width + 1)):
        return False, "matches_assistant_speech"
    if not allow_short_partial:
        if len(words) == 1 and phrase not in BARGE_SINGLE_WORD_COMMANDS:
            return False, "single_word_unreliable"
        if len(words) >= 2 and sum(map(len, words)) < 6:
            return False, "short_unreliable"
    return True, "recognized_user_speech"


async def _responder_transcricao(
    transcript: str,
    turn_id: int,
    output_queue,
    conversation_id: str,
    stt_completed_at=None,
    speech_received_at=None,
    silencio_envio_s=None,
) -> None:
    """Encaminha eventos do streaming para o loop WebSocket, sem escrever no socket."""
    from api.voice import streaming_resposta

    stream = streaming_resposta(
        transcript,
        continuous_voice=True,
        generation_id=turn_id,
        conversation_id=conversation_id,
        stt_completed_at=stt_completed_at,
        speech_received_at=speech_received_at,
        silencio_envio_s=silencio_envio_s,
    )
    try:
        async for event in stream:
            if event.get("type") == "transcript":
                continue
            await output_queue.put((turn_id, event))
    except asyncio.CancelledError:
        raise
    except Exception as error:
        await output_queue.put((turn_id, {
            "type": "stream_error",
            "message": f"{type(error).__name__}: {error}",
        }))
        await output_queue.put((turn_id, {"type": "audio_done", "available": False}))
    finally:
        await stream.aclose()


async def websocket_wakeword(websocket: WebSocket) -> None:
    """Captura PCM, reconhece wake word e transmite texto/audio progressivamente."""
    from config import AILA_API_TOKEN

    offered_protocols = websocket.scope.get("subprotocols", [])
    expected_token_protocol = f"aila-token.{AILA_API_TOKEN}"
    if "aila-wake-v1" not in offered_protocols or expected_token_protocol not in offered_protocols:
        await websocket.close(code=1008, reason="Autorizacao invalida")
        return

    if _SESSION_LOCK.locked():
        await websocket.close(code=1013, reason="Ja existe uma sessao de voz ativa")
        return

    await _SESSION_LOCK.acquire()
    stt = None
    response_task = None
    try:
        await websocket.accept(subprotocol="aila-wake-v1")
        try:
            import router as router_module
        except ModuleNotFoundError:
            from api import router as router_module
        try:
            conversation = router_module.resolve_voice_conversation(
                websocket.query_params.get("conversation_id")
            )
        except HTTPException as error:
            await websocket.close(code=1008, reason=error.detail)
            return
        conversation_id = conversation["id"]
        await websocket.send_json({
            "type": "conversation", "conversation_id": conversation_id,
        })
        await _send_state(websocket, "loading", "Carregando wake word e Nemotron locais...")

        def initialize():
            from core.stt.nemotron import NemotronStreamingSTT
            from core.wakeword import LocalWakeWordDetector

            detector = LocalWakeWordDetector(
                threshold=WAKE_THRESHOLD,
                consecutive=WAKE_CONSECUTIVE_FRAMES,
                min_dbfs=WAKE_MIN_DBFS,
            )
            recognizer = NemotronStreamingSTT(sample_rate=SAMPLE_RATE, language="pt-BR")
            recognizer.start()
            return detector, recognizer

        detector, stt = await run_in_threadpool(initialize)
        mode = "wake"
        resume_mode = "wake"
        paused = False
        last_wake_at = -WAKE_COOLDOWN_SECONDS
        last_user_activity = 0.0
        last_final_at = 0.0
        turn_speech_received_at = None
        response_speech_received_at = None
        pending_transcripts: list[str] = []
        pending_events: list[dict[str, str]] = []
        response_events = asyncio.Queue(maxsize=32)
        active_turn_id = None
        response_task_id = None
        next_turn_id = 0
        audio_sequence = 0
        pending_audio_acks = set()
        response_audio_started = False
        response_audio_delivered = False
        assistant_text = ""
        client_vad_metrics = {}
        client_vad_metrics_at = 0.0
        audio_window_blocked = False
        last_interrupted_turn_id = None
        barge_preroll = collections.deque(maxlen=BARGE_IN_PREROLL_FRAMES)
        barge_voice_frames = 0
        barge_stt_active = False
        barge_stt_quiet_frames = 0
        barge_stt_total_frames = 0
        barge_retry_after = 0.0
        barge_candidate_started = 0.0
        outbound_task = None
        receive_task = asyncio.create_task(websocket.receive())

        stt.on_partial(lambda event: pending_events.append({"type": "partial", "text": event.text}))
        stt.on_final(lambda event: pending_events.append({"type": "final", "text": event.text}))
        await _send_state(websocket, "wake", "Estou aguardando voce dizer AILA.")

        async def process_stt_events(now):
            nonlocal mode, last_user_activity, last_final_at, turn_speech_received_at
            for event in pending_events:
                if event["type"] == "partial":
                    if mode in {"command", "continue"} and turn_speech_received_at is None:
                        turn_speech_received_at = now
                    last_user_activity = now
                    if pending_transcripts:
                        last_final_at = now
                    if mode == "command":
                        mode = "continue"
                        _log.info("modo alterado: continue")
                        await _send_state(
                            websocket, "continue",
                            "Conversa ativa. Pode continuar falando ou encerrar quando concluir.",
                        )
                    await websocket.send_json(event)
                elif event["type"] == "final" and event["text"].strip():
                    if mode in {"command", "continue"} and turn_speech_received_at is None:
                        turn_speech_received_at = now
                    recognized = " ".join(event["text"].split())
                    last_user_activity = now
                    if mode == "command":
                        mode = "continue"
                        _log.info("modo alterado: continue")
                        await _send_state(
                            websocket, "continue",
                            "Conversa ativa. Pode continuar falando ou encerrar quando concluir.",
                        )
                    if _is_filler_only(recognized):
                        if pending_transcripts:
                            last_final_at = now
                        continue
                    pending_transcripts.append(recognized)
                    last_final_at = now
                    await websocket.send_json({"type": "segment", "text": recognized})

        async def feed_barge_audio(frame):
            """Use local Nemotron speech output to confirm an energy candidate."""
            pending_events.clear()
            await run_in_threadpool(stt.send_audio, frame)
            detected = None
            for event in pending_events:
                if event.get("type") not in {"partial", "final"}:
                    continue
                candidate = " ".join(event.get("text", "").split())
                accepted, verdict = _is_confirmed_barge_speech(
                    candidate,
                    assistant_text,
                    allow_short_partial=event.get("type") == "partial",
                )
                if candidate:
                    _log.debug(
                        f"[Voz stream {active_turn_id}] fala candidata Nemotron: "
                        f"chars={len(candidate)} verdict={verdict} "
                        f"assistant_words={len(_normalize_vad_text(assistant_text).split())}"
                    )
                if accepted:
                    detected = candidate
            return detected

        async def schedule_outbound_read():
            nonlocal outbound_task, audio_window_blocked
            if len(pending_audio_acks) >= AUDIO_ACK_WINDOW:
                if not audio_window_blocked:
                    audio_window_blocked = True
                    set_backpressure(len(pending_audio_acks), turn_id=f"wake-{active_turn_id}")
                    _log.debug("[Voz stream %s] backpressure: aguardando ACKs outstanding=%d", active_turn_id, len(pending_audio_acks))
                return
            audio_window_blocked = False
            if outbound_task is None:
                outbound_task = asyncio.create_task(response_events.get())

        async def send_response_event(turn_id, event):
            nonlocal audio_sequence, resume_mode, response_audio_started, response_audio_delivered, assistant_text
            if turn_id != active_turn_id:
                return
            event_type = event.get("type")
            if event_type == "response_done":
                action = event.get("action", "continuar")
                resume_mode = "continue" if action == "continuar" else "wake"
                _log.info(f"[Voz stream {turn_id}] modo alterado: {resume_mode}")
            if event_type == "llm_done":
                _log.debug(f"[Voz stream {turn_id}] geracao textual concluida")
            if event_type == "text_delta":
                assistant_text += event.get("text", "")
            if event_type == "audio_done":
                _log.debug(f"[Voz stream {turn_id}] geracao TTS concluida; aguardando playback_done")
            if event_type == "audio_chunk":
                if not response_audio_started:
                    response_audio_started = True
                    await _send_state(websocket, "responding", "A AILA está falando. Você pode interrompê-la falando.")
                audio_sequence += 1
                event["seq"] = audio_sequence
                pending_audio_acks.add(audio_sequence)
            event["turn_id"] = turn_id
            await websocket.send_json(event)
            if event_type == "audio_chunk":
                if not response_audio_delivered:
                    response_audio_delivered = True
                    elapsed = (
                        (time.monotonic() - response_speech_received_at) * 1000
                        if response_speech_received_at is not None else None
                    )
                    if elapsed is not None:
                        _log.debug(
                            f"[Voz stream {turn_id}] latencia primeira fala→audio entregue ao WebSocket: "
                            f"{elapsed:.1f} ms"
                        )
                _log.debug(
                    f"[Voz stream {turn_id}] audio entregue ao WebSocket: "
                    f"seq={audio_sequence} bytes={event.get('audio_bytes', 0)} "
                    f"pendentes={len(pending_audio_acks)}"
                )

        async def interrupt_response(
            reason: str,
            replay_frames,
            recognized_transcript: str | None = None,
            detection_latency_ms: float | None = None,
        ):
            nonlocal active_turn_id, response_task, response_task_id
            nonlocal mode, resume_mode, last_user_activity, last_final_at, pending_audio_acks
            nonlocal outbound_task, last_interrupted_turn_id, barge_voice_frames
            nonlocal barge_stt_active, barge_stt_quiet_frames, barge_stt_total_frames
            candidate_duration_ms = (
                barge_stt_total_frames * 80 if reason == "server_stt_vad"
                else len(replay_frames) * 80
            )
            interrupted_id = active_turn_id
            if interrupted_id is None:
                return
            active_turn_id = None
            last_interrupted_turn_id = interrupted_id
            resume_mode = "continue"
            mode = "continue"
            last_user_activity = time.monotonic()
            pending_transcripts.clear()
            pending_audio_acks.clear()
            barge_voice_frames = 0
            barge_stt_active = False
            barge_stt_quiet_frames = 0
            barge_stt_total_frames = 0
            if outbound_task is not None:
                outbound_task.cancel()
                await asyncio.gather(outbound_task, return_exceptions=True)
                outbound_task = None
            task = response_task if response_task_id == interrupted_id else None
            response_task = None
            response_task_id = None
            if task is not None and not task.done():
                task.cancel()
            safe_reason = reason if reason in {"server_stt_vad", "client_cancel"} else "other"
            record_barge_in(safe_reason, turn_id=f"wake-{interrupted_id}")
            _log.info(
                f"[Voz stream {interrupted_id}] interrupcao confirmada motivo={safe_reason}; "
                f"rms_dbfs={_rms_dbfs(replay_frames[-1]) if replay_frames else 'n/a'}; "
                f"limiar_dbfs={BARGE_IN_THRESHOLD_DBFS}; duracao_candidato_ms={candidate_duration_ms}; "
                f"browser_mic_dbfs={client_vad_metrics.get('mic_dbfs', 'n/a')}; "
                f"candidate_to_confirm_ms={round(detection_latency_ms, 1) if detection_latency_ms is not None else 'n/a'}; "
                f"player_paused={client_vad_metrics.get('player_paused', 'n/a')}; "
                f"player_time={client_vad_metrics.get('player_time', 'n/a')}; "
                f"player_has_played={client_vad_metrics.get('player_has_played', 'n/a')}; "
                f"player_ready_state={client_vad_metrics.get('player_ready_state', 'n/a')}; "
                f"echo_cancellation={client_vad_metrics.get('echo_cancellation', 'n/a')}"
                f"; metric_age_ms={int((time.monotonic() - client_vad_metrics_at) * 1000) if client_vad_metrics_at else 'n/a'}"
            )
            await websocket.send_json({
                "type": "turn_interrupted",
                "turn_id": interrupted_id,
                "reason": reason,
                "detection_latency_ms": detection_latency_ms,
            })
            if task is not None and not task.done():
                await asyncio.wait({task}, timeout=0.35)
            await run_in_threadpool(detector.reset)
            await run_in_threadpool(stt.reset)
            await _send_state(websocket, "continue", "Interrompida. Estou ouvindo voce.")
            barge_preroll.clear()
            if recognized_transcript:
                recognized = " ".join(recognized_transcript.split())
                if _normalize_vad_text(recognized) not in BARGE_SINGLE_WORD_COMMANDS:
                    pending_transcripts.append(recognized)
                    last_final_at = time.monotonic()
                    await websocket.send_json({"type": "segment", "text": recognized})
            else:
                for frame in replay_frames:
                    pending_events.clear()
                    await run_in_threadpool(stt.send_audio, frame)
                    await process_stt_events(time.monotonic())

        while True:
            await schedule_outbound_read()
            waiters = {receive_task}
            if outbound_task is not None:
                waiters.add(outbound_task)
            done, _ = await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)

            if outbound_task is not None and outbound_task in done:
                turn_id, event = outbound_task.result()
                outbound_task = None
                await send_response_event(turn_id, event)

            if receive_task in done:
                message = receive_task.result()
                if message["type"] == "websocket.disconnect":
                    _log.debug(
                        f"[Wake word] WebSocket disconnected: "
                        f"code={message.get('code')}, reason={message.get('reason')!r}"
                    )
                    break
                receive_task = asyncio.create_task(websocket.receive())

                if message.get("text"):
                    try:
                        control = json.loads(message["text"])
                    except json.JSONDecodeError:
                        await websocket.send_json({"type": "error", "message": "Comando de sessao invalido."})
                        continue
                    command = control.get("type")
                    control_turn_id = control.get("turn_id")
                    if command == "stop":
                        break
                    if command == "client_ready":
                        _log.debug(
                            f"[Voz stream] cliente pronto: version={control.get('version')} "
                            f"mime={control.get('mime_type')} "
                            f"mse_supported={control.get('mse_supported')} "
                            f"audio_supported={control.get('audio_supported')} "
                            f"echo_cancellation={control.get('echo_cancellation')} "
                            f"noise_suppression={control.get('noise_suppression')} "
                            f"auto_gain_control={control.get('auto_gain_control')}"
                        )
                        continue
                    if command == "vad_metrics":
                        if control_turn_id == active_turn_id:
                            client_vad_metrics = control
                            client_vad_metrics_at = time.monotonic()
                        continue
                    if command == "audio_ack":
                        if control_turn_id == active_turn_id:
                            was_pending = control.get("seq") in pending_audio_acks
                            pending_audio_acks.discard(control.get("seq"))
                            if was_pending and (
                                audio_window_blocked or len(pending_audio_acks) == AUDIO_ACK_WINDOW - 1
                            ):
                                _log.debug(
                                    f"[Voz stream {active_turn_id}] ACK recebido: "
                                    f"seq={control.get('seq')} outstanding={len(pending_audio_acks)}"
                                )
                        continue
                    if command == "barge_in":
                        if control_turn_id == active_turn_id:
                            await interrupt_response(control.get("reason", "client_cancel"), [])
                        continue
                    if command == "pause":
                        paused = True
                        continue
                    if command == "resume":
                        if active_turn_id is not None:
                            if control_turn_id != active_turn_id:
                                continue
                            _log.debug(f"[Voz stream {active_turn_id}] playback concluido")
                            active_turn_id = None
                            pending_audio_acks.clear()
                            barge_preroll.clear()
                            last_interrupted_turn_id = None
                        elif control_turn_id is not None and control_turn_id == last_interrupted_turn_id:
                            continue
                        paused = False
                        mode = resume_mode
                        last_wake_at = -WAKE_COOLDOWN_SECONDS
                        await run_in_threadpool(detector.reset)
                        await run_in_threadpool(stt.reset)
                        last_user_activity = time.monotonic()
                        pending_transcripts.clear()
                        if mode == "continue":
                            _log.info("modo alterado: continue")
                            await _send_state(websocket, "continue", "Conversa ativa. Pode continuar falando.")
                        else:
                            _log.info("modo alterado: wake")
                            await _send_state(websocket, "wake", "Aguardando a palavra AILA.")
                        continue
                    continue

                pcm16 = message.get("bytes")
                if pcm16 is None or len(pcm16) != FRAME_BYTES:
                    if pcm16 is not None:
                        await websocket.send_json({
                            "type": "error",
                            "message": "O audio precisa chegar em quadros PCM16 mono de 80 ms/16 kHz.",
                        })
                    continue

                if active_turn_id is not None:
                    barge_preroll.append(pcm16)
                    frame_dbfs = _rms_dbfs(pcm16)
                    now = time.monotonic()
                    if barge_stt_active:
                        barge_stt_total_frames += 1
                        if frame_dbfs >= BARGE_IN_THRESHOLD_DBFS:
                            barge_stt_quiet_frames = 0
                        else:
                            barge_stt_quiet_frames += 1
                        recognized = await feed_barge_audio(pcm16)
                        if recognized:
                            frames = list(barge_preroll)
                            _log.debug(
                                f"[Voz stream {active_turn_id}] interrupcao confirmada por Nemotron: "
                                f"rms_dbfs={frame_dbfs:.1f} limiar_dbfs={BARGE_IN_THRESHOLD_DBFS} "
                                f"frames_voz={barge_voice_frames} duracao_ms={barge_stt_total_frames * 80} "
                                f"player_paused={client_vad_metrics.get('player_paused', 'n/a')} "
                                f"player_time={client_vad_metrics.get('player_time', 'n/a')}"
                            )
                            await interrupt_response(
                                "server_stt_vad", frames, recognized,
                                max(0.0, (time.monotonic() - barge_candidate_started) * 1000),
                            )
                            continue
                        if (barge_stt_quiet_frames >= BARGE_IN_QUIET_FRAMES or
                                barge_stt_total_frames >= BARGE_IN_SPEECH_MAX_FRAMES):
                            if barge_stt_quiet_frames >= BARGE_IN_QUIET_FRAMES:
                                await run_in_threadpool(stt.stop)
                                pending_events_copy = list(pending_events)
                                for event in pending_events_copy:
                                    if event.get("type") == "final":
                                        candidate = " ".join(event.get("text", "").split())
                                        accepted, verdict = _is_confirmed_barge_speech(candidate, assistant_text)
                                        _log.debug(
                                            f"[Voz stream {active_turn_id}] VAD candidato final: "
                                            f"chars={len(candidate)} verdict={verdict} "
                                            f"duracao_ms={barge_stt_total_frames * 80}"
                                        )
                                        if accepted:
                                            await interrupt_response(
                                                "server_stt_vad", list(barge_preroll), candidate,
                                                max(0.0, (time.monotonic() - barge_candidate_started) * 1000),
                                            )
                                            break
                            if active_turn_id is not None:
                                await run_in_threadpool(stt.reset)
                                pending_events.clear()
                                _log.debug(
                                    f"[Voz stream {active_turn_id}] candidato de voz descartado: "
                                    f"motivo={'limite de duracao' if barge_stt_total_frames >= BARGE_IN_SPEECH_MAX_FRAMES else 'silencio'} "
                                    f"frames={barge_stt_total_frames} rms_dbfs={frame_dbfs:.1f} "
                                    f"limiar_dbfs={BARGE_IN_THRESHOLD_DBFS} "
                                    f"player_paused={client_vad_metrics.get('player_paused', 'n/a')}"
                                )
                                barge_stt_active = False
                                barge_stt_quiet_frames = 0
                                barge_stt_total_frames = 0
                                barge_voice_frames = 0
                                barge_retry_after = now + BARGE_IN_RETRY_COOLDOWN_SECONDS
                                barge_candidate_started = 0.0
                                barge_preroll.clear()
                        continue

                    if frame_dbfs >= BARGE_IN_THRESHOLD_DBFS:
                        barge_voice_frames += 1
                    else:
                        barge_voice_frames = 0
                    if (barge_voice_frames >= BARGE_IN_CONSECUTIVE_FRAMES and
                            now >= barge_retry_after):
                        candidate_frames = list(barge_preroll)
                        barge_stt_active = True
                        barge_stt_quiet_frames = 0
                        barge_stt_total_frames = 0
                        barge_candidate_started = now
                        await run_in_threadpool(stt.reset)
                        pending_events.clear()
                        _log.debug(
                            f"[Voz stream {active_turn_id}] candidato de interrupcao por energia: "
                            f"rms_dbfs={frame_dbfs:.1f} limiar_dbfs={BARGE_IN_THRESHOLD_DBFS} "
                            f"frames_consecutivos={barge_voice_frames} duracao_ms={barge_voice_frames * 80} "
                            f"player_paused={client_vad_metrics.get('player_paused', 'n/a')} "
                            f"player_time={client_vad_metrics.get('player_time', 'n/a')} "
                            f"echo_cancellation={client_vad_metrics.get('echo_cancellation', 'n/a')}"
                        )
                        for candidate_frame in candidate_frames:
                            barge_stt_total_frames += 1
                            recognized = await feed_barge_audio(candidate_frame)
                            if recognized:
                                _log.debug(
                                    f"[Voz stream {active_turn_id}] interrupcao confirmada por Nemotron: "
                                    f"rms_dbfs={frame_dbfs:.1f} limiar_dbfs={BARGE_IN_THRESHOLD_DBFS} "
                                    f"frames_voz={barge_voice_frames} duracao_ms={barge_stt_total_frames * 80}"
                                )
                                await interrupt_response(
                                    "server_stt_vad", candidate_frames, recognized,
                                    max(0.0, (time.monotonic() - barge_candidate_started) * 1000),
                                )
                                break
                        if active_turn_id is None:
                            continue
                    continue

                if paused or mode == "processing":
                    continue

                if mode == "wake":
                    def process_wake_frame():
                        return detector.process_frame(pcm16)

                    score, triggered = await run_in_threadpool(process_wake_frame)
                    now = time.monotonic()
                    if triggered and now - last_wake_at >= WAKE_COOLDOWN_SECONDS:
                        mode = "command"
                        _log.info("modo alterado: command")
                        turn_speech_received_at = None
                        resume_mode = "continue"
                        last_user_activity = now
                        last_final_at = 0.0
                        pending_transcripts.clear()
                        last_wake_at = now
                        await run_in_threadpool(stt.reset)
                        await websocket.send_json({"type": "wake", "score": score})
                        await _send_state(websocket, "command", "AILA ativada. Pode falar.")
                    continue

                pending_events.clear()
                if (
                    mode in {"command", "continue"}
                    and turn_speech_received_at is None
                    and _rms_dbfs(pcm16) >= VOICE_START_METRIC_THRESHOLD_DBFS
                ):
                    turn_speech_received_at = time.monotonic()
                await run_in_threadpool(stt.send_audio, pcm16)
                now = time.monotonic()
                await process_stt_events(now)

                transcript = " ".join(pending_transcripts)
                espera_envio_s = _espera_envio(transcript)
                if pending_transcripts and now - last_final_at >= espera_envio_s:
                    pending_transcripts.clear()
                    mode = "processing"
                    next_turn_id += 1
                    active_turn_id = next_turn_id
                    assistant_text = ""
                    client_vad_metrics = {}
                    client_vad_metrics_at = 0.0
                    audio_sequence = 0
                    pending_audio_acks.clear()
                    response_audio_started = False
                    response_audio_delivered = False
                    response_speech_received_at = turn_speech_received_at or now
                    turn_speech_received_at = None
                    barge_preroll.clear()
                    barge_voice_frames = 0
                    barge_stt_active = False
                    barge_stt_quiet_frames = 0
                    barge_stt_total_frames = 0
                    barge_retry_after = 0.0
                    barge_candidate_started = 0.0
                    await websocket.send_json({
                        "type": "turn_start",
                        "turn_id": active_turn_id,
                        "conversation_id": conversation_id,
                        "transcricao": transcript,
                        "audio_mime_type": "audio/mpeg",
                    })
                    await _send_state(websocket, "processing", "Preparando resposta em texto e audio...")
                    response_task = asyncio.create_task(
                        _responder_transcricao(
                            transcript,
                            active_turn_id,
                            response_events,
                            conversation_id=conversation_id,
                            stt_completed_at=last_final_at or now,
                            speech_received_at=response_speech_received_at,
                            silencio_envio_s=espera_envio_s,
                        )
                    )
                    response_task_id = active_turn_id
                    continue

                if mode in {"command", "continue"}:
                    elapsed = now - last_user_activity
                    idle_timeout = (
                        CONTINUE_IDLE_TIMEOUT_SECONDS
                        if mode == "continue"
                        else COMMAND_IDLE_TIMEOUT_SECONDS
                    )
                    if elapsed >= idle_timeout:
                        previous_mode = mode
                        mode = "wake"
                        _log.info("modo alterado: wake")
                        resume_mode = "wake"
                        pending_transcripts.clear()
                        await run_in_threadpool(detector.reset)
                        await run_in_threadpool(stt.reset)
                        message_text = (
                            "Sem fala por 15 segundos. Aguardando a palavra AILA."
                            if previous_mode == "continue"
                            else "Nao ouvi uma frase. Aguardando a palavra AILA."
                        )
                        await _send_state(websocket, "wake", message_text)

    except WebSocketDisconnect as error:
        _log.debug("WebSocket fechado: code=%s", error.code)
    except Exception as error:
        _log.error("sessao encerrada com erro: %s", type(error).__name__)
        try:
            await websocket.send_json({"type": "error", "message": str(error)})
        except Exception:
            pass
    finally:
        tasks = [
            task for task in (
                response_task,
                locals().get("receive_task"),
                locals().get("outbound_task"),
            )
            if task is not None
        ]
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if stt is not None:
            await run_in_threadpool(stt.close)
        try:
            await websocket.close()
        except Exception:
            pass
        _SESSION_LOCK.release()
