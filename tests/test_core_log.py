import json
import logging
import tempfile
import unittest
import time
from pathlib import Path
from unittest.mock import patch

from core import log as aila_log


class CoreLogTests(unittest.TestCase):
    def test_formatter_includes_milliseconds_level_channel_and_turn(self):
        record = logging.LogRecord("aila.test", logging.INFO, "", 0, "safe event", (), None)
        record.created = 1_782_000_000.125
        record.msecs = 125
        record.aila_channel = "voz"
        record.aila_turn = "turn-abc123"
        line = aila_log._AilaFormatter(
            "%(asctime)s %(levelname)s [%(aila_channel)s turno=%(aila_turn)s] %(message)s"
        ).format(record)
        self.assertRegex(line, r"^\d{2}:\d{2}:\d{2}\.\d{3} INFO \[voz turno=turn-abc123\] safe event$")

    def test_debug_does_not_pass_info_console_filter(self):
        filt = aila_log._ConsoleFilter("resumo")
        debug = logging.LogRecord("aila.test", logging.DEBUG, "", 0, "debug detail", (), None)
        info = logging.LogRecord("aila.test", logging.INFO, "", 0, "detail", (), None)
        info.console_visible = False
        visible = logging.LogRecord("aila.test", logging.INFO, "", 0, "summary", (), None)
        visible.console_visible = True
        self.assertFalse(filt.filter(debug))
        self.assertFalse(filt.filter(info))
        self.assertTrue(filt.filter(visible))

    def test_turn_summary_and_jsonl_have_required_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            fake_config = {"root": Path(folder), "level": "info", "console": "resumo", "directory": "logs", "max_mb": 5, "backups": 5}
            with patch.object(aila_log, "_config", return_value=fake_config):
                aila_log.configure_logging(force=True)
                base = time.monotonic()
                with aila_log.turno_context("voz", "t-test") as state:
                    aila_log.mark_time("speech_end", base)
                    aila_log.mark_time("stt_ready", base + 0.01)
                    aila_log.mark_time("stream_start", base + 0.02)
                    aila_log.mark_time("first_token", base + 0.03)
                    aila_log.record_llm_call("resposta", 1000, 100, 850, 150, 50)
                    aila_log.record_tool("delegar_para_agente", 20)
                    aila_log.update_turn(
                        chars_gerados=20, chars_falados=18, cortada_por_limite=False,
                        espera_envio_s=1.5,
                    )
                    aila_log.record_barge_in("vad")
                    aila_log.record_audio_chunk(1024)
                    aila_log.set_backpressure(3)
                    self.assertIn("espera envio 1.5s", aila_log._summary(state))
                file = Path(folder) / "logs" / "turnos.jsonl"
                payload = json.loads(file.read_text(encoding="utf-8").splitlines()[0])
                expected = {
                    "ts", "turno", "canal", "prompt_versao", "fim_fala->stt_pronto_ms",
                    "stt_pronto->inicio_stream_ms", "inicio_stream->primeiro_token_ms",
                    "primeiro_token->primeiro_audio_ms", "total_ate_primeiro_audio_ms",
                    "espera_envio_s",
                    "chamadas_llm", "tools", "chars_gerados", "chars_falados",
                    "cortada_por_limite", "classificador", "barge_in", "tts", "avisos",
                }
                self.assertTrue(expected.issubset(payload))
                self.assertEqual(payload["turno"], "t-test")
                self.assertEqual(payload["espera_envio_s"], 1.5)
                self.assertEqual(payload["barge_in"]["contagem"], 1)
                self.assertEqual(payload["tts"]["backpressure_max"], 3)
                self.assertEqual(len(payload["chamadas_llm"]), 1)
                self.assertTrue((Path(folder) / "logs" / "aila.log").exists())
            aila_log.configure_logging(force=True)


    def test_uvicorn_graph_access_is_filtered_but_http_errors_remain(self):
        filt = aila_log._UvicornGraphAccessFilter()
        graph_ok = logging.LogRecord(
            "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/1.1" %s',
            ("client", "GET", "/api/graph", "HTTP/1.1", "200 OK"), None,
        )
        graph_error = logging.LogRecord(
            "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/1.1" %s',
            ("client", "GET", "/api/graph", "HTTP/1.1", "500 Internal Server Error"), None,
        )
        other_route = logging.LogRecord(
            "uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/1.1" %s',
            ("client", "GET", "/api/chat", "HTTP/1.1", "200 OK"), None,
        )
        self.assertFalse(filt.filter(graph_ok))
        self.assertTrue(filt.filter(graph_error))
        self.assertTrue(filt.filter(other_route))


if __name__ == "__main__":
    unittest.main()
