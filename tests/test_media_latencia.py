import json
import tempfile
import unittest
from pathlib import Path

from scripts.media_latencia import carregar_jsonl


class MediaLatenciaTests(unittest.TestCase):
    def test_jsonl_etapas_and_llm_tool_durations(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "turnos.jsonl"
            path.write_text(json.dumps({
                "fim_fala->stt_pronto_ms": 12.5,
                "stt_pronto->inicio_stream_ms": 3000,
                "inicio_stream->primeiro_token_ms": 400,
                "primeiro_token->primeiro_audio_ms": 800,
                "total_ate_primeiro_audio_ms": 4200,
                "chamadas_llm": [{"duracao_ms": 380}],
                "tools": [{"duracao_ms": 23}],
            }) + "\n", encoding="utf-8")
            result = carregar_jsonl(path)
        self.assertEqual(result["fim_fala->stt_pronto_ms"], [12.5])
        self.assertEqual(result["stt_pronto->inicio_stream_ms"], [3000.0])
        self.assertEqual(result["chamadas_llm.duracao_ms"], [380.0])
        self.assertEqual(result["tools.duracao_ms"], [23.0])


if __name__ == "__main__":
    unittest.main()
