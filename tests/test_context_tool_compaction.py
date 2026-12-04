import copy
import unittest

from core.context_utils import montar_contexto_limitado


class ContextToolCompactionTests(unittest.TestCase):
    def test_old_tool_result_is_compacted_only_in_context(self):
        saved = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "pedido antigo"},
            {"role": "assistant", "tool_calls": [
                {"id": "old-1", "type": "function", "function": {"name": "ler", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "old-1", "name": "ler", "content": "X" * 2000},
            {"role": "assistant", "content": "resposta antiga"},
            {"role": "user", "content": "pedido atual"},
        ]
        saved_before = copy.deepcopy(saved)

        context = montar_contexto_limitado(saved, "system", ctx_tool_antigo_chars=120)

        old_result = next(message for message in context if message.get("tool_call_id") == "old-1")
        self.assertLessEqual(len(old_result["content"]), 120)
        self.assertIn("2000 chars no original", old_result["content"])
        self.assertEqual(saved, saved_before)
        self.assertEqual(len(saved[3]["content"]), 2000)

    def test_active_tool_result_is_whole_under_cap_and_capped_above_it(self):
        active_result = "R" * 11000
        saved = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "pedido atual"},
            {"role": "assistant", "tool_calls": [
                {"id": "active-1", "type": "function", "function": {"name": "ler", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "active-1", "name": "ler", "content": active_result},
        ]

        context = montar_contexto_limitado(saved, "system", ctx_tool_ativo_chars=12000)
        result = next(message for message in context if message.get("tool_call_id") == "active-1")
        self.assertEqual(result["content"], active_result)

        over_limit = "R" * 13000
        saved[-1]["content"] = over_limit
        capped_context = montar_contexto_limitado(saved, "system", ctx_tool_ativo_chars=12000)
        capped_result = next(message for message in capped_context if message.get("tool_call_id") == "active-1")
        self.assertLessEqual(len(capped_result["content"]), 12000)

    def test_tool_call_result_pairs_remain_valid(self):
        saved = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "pedido antigo"},
            {"role": "assistant", "tool_calls": [
                {"id": "pair-a", "type": "function", "function": {"name": "a", "arguments": "{}"}},
                {"id": "pair-b", "type": "function", "function": {"name": "b", "arguments": "{}"}},
            ]},
            {"role": "tool", "tool_call_id": "pair-a", "name": "a", "content": "A" * 2000},
            {"role": "tool", "tool_call_id": "pair-b", "name": "b", "content": "B" * 2000},
            {"role": "assistant", "content": "concluído"},
            {"role": "user", "content": "pedido atual"},
        ]

        context = montar_contexto_limitado(saved, "system", ctx_tool_antigo_chars=120)
        assistant = next(message for message in context if message.get("tool_calls"))
        call_ids = {call["id"] for call in assistant["tool_calls"]}
        result_ids = {message["tool_call_id"] for message in context if message.get("role") == "tool"}
        self.assertEqual(call_ids, {"pair-a", "pair-b"})
        self.assertEqual(result_ids, call_ids)
        self.assertTrue(all(len(message["content"]) <= 120 for message in context if message.get("role") == "tool"))

    def test_only_earlier_iteration_in_active_turn_is_compacted(self):
        saved = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "pedido"},
            {"role": "assistant", "tool_calls": [
                {"id": "iter-1", "type": "function", "function": {"name": "a", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "iter-1", "name": "a", "content": "A" * 6000},
            {"role": "assistant", "tool_calls": [
                {"id": "iter-2", "type": "function", "function": {"name": "b", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "iter-2", "name": "b", "content": "B" * 6000},
        ]
        saved_before = copy.deepcopy(saved)
        context = montar_contexto_limitado(saved, "system", ctx_tool_ativo_chars=8000)
        earlier = next(m for m in context if m.get("tool_call_id") == "iter-1")
        latest = next(m for m in context if m.get("tool_call_id") == "iter-2")
        self.assertLessEqual(len(earlier["content"]), 4000)
        self.assertIn("6000 chars no original", earlier["content"])
        self.assertEqual(latest["content"], "B" * 6000)
        self.assertEqual(saved, saved_before)
        calls = {tc["id"] for m in context if m.get("tool_calls") for tc in m["tool_calls"]}
        results = {m["tool_call_id"] for m in context if m.get("role") == "tool"}
        self.assertEqual(calls, results)

    def test_24_message_window_keeps_tool_call_result_pair(self):
        saved = [{"role": "system", "content": "system"}]
        for i in range(3):
            saved.append({"role": "user", "content": f"old-{i}"})
        saved.append({"role": "assistant", "tool_calls": [
            {"id": "edge", "type": "function", "function": {"name": "x", "arguments": "{}"}}
        ]})
        saved.append({"role": "tool", "tool_call_id": "edge", "name": "x", "content": "ok"})
        for i in range(23):
            saved.append({"role": "user", "content": f"recent-{i}"})
        context = montar_contexto_limitado(saved, "system", max_mensagens=24)
        self.assertEqual(context[0]["role"], "system")
        self.assertLessEqual(len(context) - 1, 26)  # 24 + recuo para fechar o par na borda.
        calls = {tc["id"] for m in context if m.get("tool_calls") for tc in m["tool_calls"]}
        results = {m["tool_call_id"] for m in context if m.get("role") == "tool"}
        self.assertEqual(calls, {"edge"})
        self.assertEqual(results, {"edge"})

    def test_subagent_can_keep_previous_iteration_limit(self):
        saved = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "pedido"},
            {"role": "assistant", "tool_calls": [
                {"id": "old-iteration", "type": "function", "function": {"name": "a", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "old-iteration", "name": "a", "content": "A" * 9000},
            {"role": "assistant", "tool_calls": [
                {"id": "latest", "type": "function", "function": {"name": "b", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "latest", "name": "b", "content": "ok"},
        ]
        context = montar_contexto_limitado(
            saved, "system", ctx_tool_ativo_chars=12000,
            ctx_tool_iteracao_anterior_chars=12000,
        )
        previous = next(m for m in context if m.get("tool_call_id") == "old-iteration")
        self.assertEqual(previous["content"], "A" * 9000)

    def test_completed_turn_tool_results_use_consumed_limit(self):
        saved = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "pedido"},
            {"role": "assistant", "tool_calls": [
                {"id": "done", "type": "function", "function": {"name": "a", "arguments": "{}"}}
            ]},
            {"role": "tool", "tool_call_id": "done", "name": "a", "content": "A" * 2000},
            {"role": "assistant", "content": "final"},
        ]
        context = montar_contexto_limitado(saved, "system", ctx_tool_antigo_chars=100)
        result = next(m for m in context if m.get("tool_call_id") == "done")
        self.assertLessEqual(len(result["content"]), 100)
        self.assertIn("2000 chars no original", result["content"])


if __name__ == "__main__":
    unittest.main()
