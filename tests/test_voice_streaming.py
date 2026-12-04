import asyncio
import json
import time
import unittest
import threading
from types import SimpleNamespace
from unittest.mock import patch

from api.voice import (
    VoiceSpeechLimiter,
    _extract_speech_chunks,
    _log_voice_turn,
    _replace_voice_history_text,
    _send_text_to_tts,
)
from api.wakeword import _rms_dbfs
from core.agent import Agent
from core import log as aila_log


class VoiceStreamHelpersTest(unittest.TestCase):
    def test_segmenter_keeps_punctuation_and_tail(self):
        chunks, tail = _extract_speech_chunks("Olá. Como vai?", force=True)
        self.assertEqual(chunks, ["Olá.", "Como vai?"])
        self.assertEqual(tail, "")

    def test_segmenter_splits_long_text_on_word_boundary(self):
        original = "palavra " * 45
        chunks, tail = _extract_speech_chunks(original)
        self.assertTrue(chunks)
        self.assertTrue(all(len(chunk) <= 240 for chunk in chunks))
        self.assertEqual(" ".join([*chunks, tail]).strip(), original.strip())

    def test_segmenter_does_not_split_inside_url_or_relative_path(self):
        chunks, tail = _extract_speech_chunks(
            "Veja https://github.com/equipe/projeto. Depois leia core/tts.py.",
            force=True,
        )
        self.assertEqual(
            chunks,
            ["Veja https://github.com/equipe/projeto.", "Depois leia core/tts.py."],
        )
        self.assertEqual(tail, "")

    def test_voice_max_chars_finishes_sentence_then_requests_continuation(self):
        limiter = VoiceSpeechLimiter(10)
        self.assertEqual(limiter.accept("123456789"), (True, False))
        self.assertEqual(limiter.accept("0 ainda continua"), (True, False))
        self.assertEqual(limiter.accept(" ate aqui."), (True, True))
        self.assertTrue(limiter.truncated)
        self.assertEqual(limiter.accept("nao deve ser falado."), (False, False))

    def test_voice_limit_replaces_only_this_turn_assistant_history(self):
        history = SimpleNamespace(messages=[
            {"role": "assistant", "content": "resposta anterior"},
            {"role": "user", "content": "pergunta"},
            {"role": "assistant", "content": "resposta inteira, inclusive o trecho não falado"},
        ])

        replaced = _replace_voice_history_text(history, 1, "resposta falada")

        self.assertTrue(replaced)
        self.assertEqual(history.messages[0]["content"], "resposta anterior")
        self.assertEqual(history.messages[2]["content"], "resposta falada")

    def test_rms_dbfs_distinguishes_silence_from_voice_level(self):
        silence = bytes(1280 * 2)
        voice = (b"\x00\x20" * 1280)  # PCM16 sample 8192
        self.assertLess(_rms_dbfs(silence), -100)
        self.assertAlmostEqual(_rms_dbfs(voice), -12.04, delta=0.1)


class TtsPipelineTest(unittest.IsolatedAsyncioTestCase):
    async def test_turn_delay_is_logged_without_being_forwarded_to_voice_generator(self):
        waits = []

        async def fake_response(transcript):
            waits.append(aila_log._TURN_STATE.get()["espera_envio_s"])
            yield {"type": "done", "text": transcript}

        response = _log_voice_turn(fake_response)
        events = []
        with patch("core.log._write_jsonl"), patch("core.log.get_logger"):
            async for event in response("fala", silencio_envio_s=1.5):
                events.append(event)

        self.assertEqual(waits, [1.5])
        self.assertEqual(events, [{"type": "done", "text": "fala"}])

    async def test_flushes_final_text_before_response_done(self):
        llm_events = asyncio.Queue()
        output_events = asyncio.Queue()
        await llm_events.put(("delta", "A resposta final sem pontuação"))
        await llm_events.put(("llm_done", {"text": "A resposta final sem pontuação"}))
        await llm_events.put(("done", {
            "text": "A resposta final sem pontuação",
            "action": "continuar",
        }))

        class FakeSocket:
            def __init__(self):
                self.messages = []

            async def send(self, message):
                self.messages.append(message)

        socket = FakeSocket()
        spoken = await _send_text_to_tts(
            socket,
            lambda: None,
            llm_events,
            output_events,
            "voice-id",
            "eleven_v4",
            lambda text, model: text,
            time.monotonic(),
            asyncio.Event(),
        )

        inputs = [json.loads(message) for message in socket.messages if '"inputs"' in message]
        self.assertTrue(inputs)
        self.assertEqual(inputs[0]["inputs"][0]["text"], "A resposta final sem pontuação")
        self.assertEqual(spoken, "A resposta final sem pontuação")
        self.assertTrue(any('"close_socket": true' in message for message in socket.messages))
        event_types = []
        while not output_events.empty():
            event = await output_events.get()
            event_types.append(None if event is None else event["type"])
        self.assertIn("llm_done", event_types)
        self.assertIn("response_done", event_types)
        self.assertLess(event_types.index("llm_done"), event_types.index("response_done"))

    async def test_voice_limit_cuts_silently_cancels_generation_and_keeps_spoken_history(self):
        llm_events = asyncio.Queue()
        output_events = asyncio.Queue()
        await llm_events.put(("delta", "123456789. abcdefghijk. resto completo no texto."))

        class FakeSocket:
            def __init__(self):
                self.messages = []

            async def send(self, message):
                self.messages.append(message)

        socket = FakeSocket()
        cancel = threading.Event()
        limit_notifications = []
        with patch("config.VOZ_MAX_CHARS", 10):
            await _send_text_to_tts(
                socket, lambda: None, llm_events, output_events,
                "voice-id", "eleven_v4", lambda text, model: text,
                time.monotonic(), cancel,
                on_limit_reached=limit_notifications.append,
            )

        spoken = [
            json.loads(message)["inputs"][0]["text"]
            for message in socket.messages if '"inputs"' in message
        ]
        self.assertEqual(spoken, ["123456789.", "abcdefghijk."])
        self.assertTrue(cancel.is_set())
        self.assertEqual(limit_notifications, ["123456789. abcdefghijk."])
        self.assertTrue(any('"close_socket": true' in message for message in socket.messages))
        events = []
        while not output_events.empty():
            event = await output_events.get()
            if event and event["type"] in ("llm_done", "response_done"):
                events.append(event)
        self.assertTrue(events)
        self.assertTrue(all(event["text"] == "123456789. abcdefghijk." for event in events))
        self.assertTrue(any(event["type"] == "response_done" for event in events))

    async def test_receiver_forwards_chunks_in_order_and_emits_audio_done(self):
        from api.voice import _receive_tts_audio

        class FakeSocket:
            def __init__(self):
                self.messages = iter([
                    json.dumps({"audio": "AAECAw=="}),
                    json.dumps({"audio": "BQYH"}),
                    json.dumps({"is_final": True}),
                ])

            async def recv(self):
                return next(self.messages)

        output_events = asyncio.Queue()
        await _receive_tts_audio(FakeSocket(), output_events, asyncio.Event(), 17, time.monotonic())
        first = await output_events.get()
        second = await output_events.get()
        final = await output_events.get()
        self.assertEqual([first["data"], second["data"]], ["AAECAw==", "BQYH"])
        self.assertEqual([first["audio_bytes"], second["audio_bytes"]], [4, 3])
        self.assertEqual(final["type"], "audio_done")

    async def test_receiver_reports_disconnect_and_finishes_audio_state(self):
        from api.voice import _receive_tts_audio

        class DisconnectedSocket:
            async def recv(self):
                raise ConnectionError("test disconnect")

        output_events = asyncio.Queue()
        await _receive_tts_audio(DisconnectedSocket(), output_events, asyncio.Event(), 18, time.monotonic())
        self.assertEqual((await output_events.get())["type"], "audio_error")
        self.assertEqual((await output_events.get())["type"], "audio_done")


class AgentCancellationTest(unittest.TestCase):
    def test_cancel_closes_llm_stream_and_keeps_partial_assistant_turn(self):
        cancel = threading.Event()
        closed = []

        def provider_stream():
            try:
                yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="primeira parte", tool_calls=[]))])
                yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=" parte atrasada", tool_calls=[]))])
            finally:
                closed.append(True)

        class FakeHistory:
            def __init__(self):
                self.messages = []

            def add_user(self, text):
                self.messages.append({"role": "user", "content": text})

            def add_assistant(self, message):
                self.messages.append(message)

        agent = Agent.__new__(Agent)
        agent.autorizacao_pendente = None
        agent.history = FakeHistory()
        agent._contexto_llm = lambda: []
        agent.llm = SimpleNamespace(chat_stream=lambda *args, **kwargs: provider_stream())

        with patch("core.agent._atualizar_modo_voz"), patch("core.agent._selecionar_tools", return_value=[]):
            stream = agent.stream_step("pedido", cancel_event=cancel)
            self.assertEqual(next(stream), "primeira parte")
            cancel.set()
            with self.assertRaises(StopIteration):
                next(stream)

        self.assertTrue(closed)
        self.assertEqual(agent.history.messages[-1], {"role": "assistant", "content": "primeira parte"})


if __name__ == "__main__":
    unittest.main()
