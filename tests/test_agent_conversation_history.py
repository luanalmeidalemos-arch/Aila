import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.agent import Agent
from memory.conversations import ConversationStore
from memory.history import History


class FakeLLM:
    def __init__(self):
        self.contexts = []
        self.tool_call_emitted = False

    def chat(self, messages, **kwargs):
        snapshot = [dict(message) for message in messages]
        self.contexts.append(snapshot)
        last_user = next(message["content"] for message in reversed(snapshot) if message["role"] == "user")
        last_user = last_user.splitlines()[-1]
        if last_user == "run tool" and not self.tool_call_emitted:
            self.tool_call_emitted = True
            function = SimpleNamespace(name="fake_tool", arguments='{"key":"value"}')
            call = SimpleNamespace(id="tool-call-1", function=function)
            return SimpleNamespace(role="assistant", content="", tool_calls=[call])
        return SimpleNamespace(role="assistant", content=f"answer to {last_user}", tool_calls=None)

    def chat_stream(self, messages, **kwargs):
        snapshot = [dict(message) for message in messages]
        self.contexts.append(snapshot)
        chunk = SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content="stream reply", tool_calls=None))]
        )
        return iter([chunk])


class AgentConversationHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.store = ConversationStore(self.root / "conversations.db")
        legacy_path = self.root / "legacy-history.json"
        self.legacy = History(history_file=legacy_path)
        self.agent = Agent.__new__(Agent)
        self.agent.llm = FakeLLM()
        self.agent.history = self.legacy
        self.agent.modo = "api"
        self.agent.autorizacao_pendente = None
        self.agent._autorizacoes_por_conversa = {}
        self.agent.fala = False

    def tearDown(self):
        self.temp_dir.cleanup()

    def _history(self, title):
        conversation = self.store.create_conversation(title)
        return History.for_conversation(conversation["id"], store=self.store)

    def test_same_agent_keeps_contexts_independent_and_can_resume_old_chat(self):
        first = self._history("first")
        second = self._history("second")
        with patch("core.agent._selecionar_tools", return_value=[]):
            self.agent.step("first secret", history=first)
            self.agent.step("second secret", history=second)
            self.agent.step("continue first", history=first)

        first_contents = [message.get("content", "") for message in first.messages]
        second_contents = [message.get("content", "") for message in second.messages]
        self.assertIn("first secret", first_contents)
        self.assertIn("continue first", first_contents)
        self.assertNotIn("second secret", first_contents)
        self.assertIn("second secret", second_contents)
        self.assertNotIn("first secret", second_contents)
        first_call_context = self.agent.llm.contexts[2]
        self.assertIn("first secret", [message.get("content", "") for message in first_call_context])
        self.assertNotIn("second secret", [message.get("content", "") for message in first_call_context])

    def test_tool_calls_and_tool_results_stay_in_the_selected_conversation(self):
        first = self._history("tools")
        second = self._history("other")
        with patch("core.agent._selecionar_tools", return_value=[]), patch(
            "core.agent.execute_tool", return_value="tool result for first"
        ):
            self.agent.step("run tool", history=first)
            self.agent.step("plain turn", history=second)

        first_messages = self.store.get_messages(first.conversation_id)
        second_messages = self.store.get_messages(second.conversation_id)
        tool_call_message = next(message for message in first_messages if message.get("tool_calls"))
        tool_result = next(message for message in first_messages if message.get("role") == "tool")
        self.assertEqual(tool_call_message["tool_calls"][0]["id"], "tool-call-1")
        self.assertEqual(tool_result["tool_call_id"], "tool-call-1")
        self.assertEqual(tool_result["content"], "tool result for first")
        self.assertFalse(any(message.get("role") == "tool" for message in second_messages))

    def test_streaming_uses_explicit_history_and_keeps_string_contract(self):
        history = self._history("stream")
        with patch("core.agent._selecionar_tools", return_value=[]):
            result = list(self.agent.stream_step("stream request", history=history))
        self.assertEqual(result, ["stream reply"])
        self.assertEqual(history.messages[-1]["content"], "stream reply")
        self.assertEqual(self.store.get_messages(history.conversation_id), history.messages)

    def test_legacy_history_remains_default_and_persists_to_json(self):
        with patch("core.agent._selecionar_tools", return_value=[]):
            self.agent.step("legacy request")
        saved = json.loads(Path(self.legacy.history_file).read_text(encoding="utf-8"))
        self.assertEqual(saved[-2]["content"], "legacy request")
        self.assertTrue(saved[-1]["content"].startswith("answer to legacy request"))

    def test_pending_authorization_is_scoped_to_history(self):
        first = self._history("pending")
        second = self._history("no pending")
        pending = {"pergunta": "confirm?", "tool_name": "fake_tool"}
        self.agent._set_pending_authorization(first, pending)
        self.assertEqual(self.agent._get_pending_authorization(first), pending)
        self.assertIsNone(self.agent._get_pending_authorization(second))
        self.assertIsNone(self.agent.autorizacao_pendente)
        self.agent.limpar_historico(first)
        self.assertIsNone(self.agent._get_pending_authorization(first))
        self.assertEqual(first.messages[-1]["role"], "system")


if __name__ == "__main__":
    unittest.main()
