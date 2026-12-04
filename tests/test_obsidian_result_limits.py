import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from core.context_utils import montar_contexto_limitado
from memory.history import History
from tools import registry
from tools.obsidian_result_utils import limitar_resultado_busca_obsidian


class ObsidianResultLimitTests(unittest.TestCase):
    def _sample_result(self):
        rows = []
        for file_index in range(137):
            number_matches = 4 if file_index < 100 else 3
            rows.append({
                "filename": f"nota-{file_index}.md",
                "score": 1.0,
                "matches": [
                    {"match": f"termo-{match_index}", "context": "x" * 420}
                    for match_index in range(number_matches)
                ],
            })
        return SimpleNamespace(content=[SimpleNamespace(
            text=json.dumps(rows, ensure_ascii=False)
        )])

    def test_137_files_511_matches_are_bounded_as_valid_json_with_notice(self):
        result = self._sample_result()
        self.assertEqual(sum(len(row["matches"]) for row in json.loads(result.content[0].text)), 511)

        output = limitar_resultado_busca_obsidian(result)
        parsed = json.loads(output)
        kept = parsed["results"]

        self.assertLessEqual(len(output), 6000)
        self.assertEqual(len(kept), 6)
        self.assertEqual(sum(len(row["matches"]) for row in kept), 12)
        self.assertTrue(all(len(row["matches"]) <= 2 for row in kept))
        self.assertTrue(all(len(match["context"]) <= 160 for row in kept for match in row["matches"]))
        self.assertEqual(parsed["aviso"], "[131 arquivos e 499 matches omitidos; refine a busca com termos mais específicos]")

    def test_context_truncation_removes_whole_json_records_and_keeps_pairing(self):
        rows = [
            {"filename": f"f{i}.md", "matches": [{"context": "C" * 400}]} for i in range(12)
        ]
        content = json.dumps({"results": rows, "aviso": "[0 arquivos e 0 matches omitidos; refine a busca com termos mais específicos]"})
        history = [
            {"role": "system", "content": "system"},
            {"role": "user", "content": "busque"},
            {"role": "assistant", "content": "", "tool_calls": [{
                "id": "ctx-call", "type": "function",
                "function": {"name": "mcp_obsidian_search_simple", "arguments": "{}"},
            }]},
            {"role": "tool", "tool_call_id": "ctx-call", "name": "mcp_obsidian_search_simple", "content": content},
        ]

        context = montar_contexto_limitado(history, "system", ctx_tool_ativo_chars=1000)
        result = next(message for message in context if message.get("role") == "tool")
        parsed = json.loads(result["content"])
        call_ids = {call["id"] for message in context for call in message.get("tool_calls", [])}

        self.assertLessEqual(len(result["content"]), 1000)
        self.assertLess(len(parsed["results"]), len(rows))
        self.assertIn("arquivos e", parsed["aviso"])
        self.assertEqual(call_ids, {result["tool_call_id"]})

    def test_unparseable_short_fallback_is_preserved_as_text(self):
        source = "resultado textual simples\nsem JSON ou estrutura especial"
        self.assertEqual(limitar_resultado_busca_obsidian(source), source)

    def test_context_length_argument_is_clamped_before_tool_execution(self):
        name = "mcp_obsidian_search_simple"
        captured = {}
        schema = {"type": "function", "function": {
            "name": name,
            "parameters": {"type": "object", "properties": {
                "query": {"type": "string"},
                "contextLength": {"type": "number", "description": "Context chars per match"},
            }},
        }}
        original = registry.FUNCTIONS.get(name)

        def fake_search(**kwargs):
            captured.update(kwargs)
            return SimpleNamespace(content=[SimpleNamespace(
                text=json.dumps([{"filename": "x.md", "matches": [{"context": "small"}]}])
            )])

        registry.TOOLS.append(schema)
        registry.FUNCTIONS[name] = fake_search
        try:
            registry.execute_tool(name, {"query": "x", "contextLength": 900})
        finally:
            registry.TOOLS.remove(schema)
            if original is None:
                registry.FUNCTIONS.pop(name, None)
            else:
                registry.FUNCTIONS[name] = original

        self.assertEqual(captured["contextLength"], 160)

    def test_storage_cap_keeps_tool_call_pair_and_saves_below_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            history = History.__new__(History)
            history.history_file = str(Path(directory) / "history.json")
            history.messages = [{"role": "system", "content": "system"}]
            history.add_assistant({
                "role": "assistant", "content": "", "tool_calls": [{
                    "id": "call-cap", "type": "function",
                    "function": {"name": "tool", "arguments": "{}"},
                }],
            })
            history.add_tool_result("call-cap", "tool", "R" * 35000)

            saved = json.loads(Path(history.history_file).read_text(encoding="utf-8"))
            result = next(message for message in saved if message.get("role") == "tool")
            call_ids = {call["id"] for call in saved[1]["tool_calls"]}

            self.assertLessEqual(len(result["content"]), 30000)
            self.assertIn("[truncado ao salvar: 35000 chars no original]", result["content"])
            self.assertEqual(call_ids, {result["tool_call_id"]})


if __name__ == "__main__":
    unittest.main()
