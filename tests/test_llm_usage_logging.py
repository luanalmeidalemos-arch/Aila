import unittest
from types import SimpleNamespace

from core.llm_client import (
    LLMClient, _chamar_com_log, _formatar_usage, ultima_chamada_llm,
)


class UsageLoggingTests(unittest.TestCase):
    def test_usage_fields_are_logged_when_present(self):
        response = SimpleNamespace(usage=SimpleNamespace(
            prompt_tokens=123,
            completion_tokens=45,
            completion_tokens_details=SimpleNamespace(reasoning_tokens=12),
            prompt_cache_hit_tokens=100,
            prompt_cache_miss_tokens=23,
        ))
        with self.assertLogs("aila.llm", level="INFO") as captured:
            returned = _chamar_com_log("chat", [{"role": "user", "content": "PRIVATE_USER_SENTINEL"}], None, lambda: response)
        output = "\n".join(captured.output)
        self.assertIs(returned, response)
        self.assertIn("prompt_tokens=123", output)
        self.assertIn("completion_tokens=45", output)
        self.assertIn("reasoning_tokens=12", output)
        self.assertIn("prompt_cache_hit_tokens=100", output)
        self.assertIn("prompt_cache_miss_tokens=23", output)
        self.assertIn("cache_hit_pct=81.3", output)
        self.assertNotIn("PRIVATE_USER_SENTINEL", output)

    def test_reasoning_tokens_are_omitted_when_provider_does_not_report_them(self):
        response = SimpleNamespace(usage=SimpleNamespace(prompt_tokens=1, completion_tokens=2))
        with self.assertLogs("aila.llm", level="INFO") as captured:
            _chamar_com_log("chat", [], None, lambda: response)
        self.assertNotIn("reasoning_tokens=", "\n".join(captured.output))

    def test_last_call_metadata_keeps_usage_and_finish_reason(self):
        response = SimpleNamespace(
            usage=SimpleNamespace(completion_tokens=8),
            choices=[SimpleNamespace(finish_reason="length")],
        )
        with self.assertLogs("aila.llm", level="INFO"):
            _chamar_com_log("chat", [], None, lambda: response)
        metadata = ultima_chamada_llm()
        self.assertIs(metadata["usage"], response.usage)
        self.assertEqual(metadata["finish_reason"], "length")

    def test_missing_or_partial_usage_does_not_raise(self):
        self.assertEqual(_formatar_usage(None), "usage indisponível")
        self.assertEqual(_formatar_usage({"prompt_tokens": 5}), "usage indisponível")
        with self.assertLogs("aila.llm", level="INFO") as captured:
            _chamar_com_log("chat", [], None, lambda: SimpleNamespace())
        self.assertIn("usage=indisponivel", "\n".join(captured.output))

    def test_stream_requests_and_logs_final_usage_chunk(self):
        captured = {}
        chunks = [
            SimpleNamespace(usage=None, choices=[SimpleNamespace(delta="hello")]),
            SimpleNamespace(
                usage=SimpleNamespace(
                    prompt_tokens=90,
                    completion_tokens=12,
                    completion_tokens_details=SimpleNamespace(reasoning_tokens=4),
                ),
                choices=[],
            ),
        ]

        class Completions:
            def create(self, **kwargs):
                captured.update(kwargs)
                return iter(chunks)

        client = LLMClient.__new__(LLMClient)
        client.model = "offline-test"
        client.client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
        with self.assertLogs("aila.llm", level="INFO") as log_capture:
            result = list(client.chat_stream([{"role": "user", "content": "x"}]))
        output = "\n".join(log_capture.output)

        self.assertEqual(len(result), 2)
        self.assertEqual(captured["stream_options"], {"include_usage": True})
        self.assertIn("prompt_tokens=90", output)
        self.assertIn("completion_tokens=12", output)
        self.assertIn("reasoning_tokens=4", output)

    def test_closing_stream_for_cancellation_is_not_logged_as_provider_failure(self):
        class Completions:
            def create(self, **kwargs):
                return iter([SimpleNamespace(usage=None, choices=[])])

        client = LLMClient.__new__(LLMClient)
        client.model = "offline-test"
        client.client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
        stream = client.chat_stream([{"role": "user", "content": "x"}])
        with self.assertLogs("aila.llm", level="INFO") as captured:
            next(stream)
            stream.close()
        self.assertNotIn("stream falhou: GeneratorExit", "\n".join(captured.output))


if __name__ == "__main__":
    unittest.main()
