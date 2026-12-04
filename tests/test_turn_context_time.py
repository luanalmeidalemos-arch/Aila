import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.agent import Agent
from memory.history import History


class TurnContextTimeTests(unittest.TestCase):
    def _history(self, path, messages=None):
        history = History.__new__(History)
        history.history_file = str(path)
        history.messages = messages or [{"role": "system", "content": "system prompt"}]
        history.contexto_tempo_turno = None
        history.turno_id = None
        history.iteracao_turno = 0
        history._salvar_historico()
        return history

    def test_time_is_frozen_across_tool_loop_when_clock_moves_to_next_minute(self):
        with tempfile.TemporaryDirectory() as directory:
            history = self._history(Path(directory) / "history.json")
            agent = Agent.__new__(Agent)
            agent.history = history
            agent.autorizacao_pendente = None
            captured = []

            class FakeLLM:
                def chat(self, messages, tools=None):
                    captured.append(json.loads(json.dumps(messages)))
                    if len(captured) == 1:
                        call = SimpleNamespace(
                            id="call-1",
                            function=SimpleNamespace(name="fake", arguments="{}"),
                        )
                        return SimpleNamespace(content="", tool_calls=[call])
                    return SimpleNamespace(content="final", tool_calls=[])

            agent.llm = FakeLLM()
            moments = [
                datetime(2026, 10, 24, 8, 11),
                datetime(2026, 10, 24, 8, 12),
            ]
            with (
                patch("core.agent._agora", side_effect=moments) as clock,
                patch("core.agent._selecionar_tools", return_value=[]),
                patch("core.agent.execute_tool", return_value="tool result"),
            ):
                self.assertEqual(agent.step("pedido"), "final")

            self.assertEqual(clock.call_count, 1)
            user_contents = [
                next(m["content"] for m in payload if m.get("role") == "user")
                for payload in captured
            ]
            self.assertEqual(user_contents[0], user_contents[1])
            self.assertIn("[CONTEXTO] Agora são 08:11", user_contents[0])
            self.assertNotIn("08:12", user_contents[1])

            saved = json.loads(Path(history.history_file).read_text(encoding="utf-8"))
            self.assertEqual(saved[1]["content"], "pedido")
            self.assertEqual(saved[-1]["role"], "assistant")
            self.assertEqual(saved[-2]["tool_call_id"], "call-1")

    def test_context_time_rendering_does_not_modify_saved_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "history.json"
            history = self._history(path, [
                {"role": "system", "content": "system prompt"},
                {"role": "user", "content": "raw user text"},
            ])
            before = path.read_bytes()
            history.contexto_tempo_turno = "[CONTEXTO] Agora são 08:11 de sábado, 24/10/2026. Período: manhã."

            context = history.contexto_para_llm()

            self.assertIn("[CONTEXTO] Agora são 08:11", context[-1]["content"])
            self.assertEqual(path.read_bytes(), before)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved[-1]["content"], "raw user text")


if __name__ == "__main__":
    unittest.main()
