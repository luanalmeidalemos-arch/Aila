import json
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.router as router_module
from config import AILA_API_TOKEN
from memory.conversations import ConversationStore
from memory.history import History


class StubAgent:
    def __init__(self, legacy_path):
        self.history = History(history_file=legacy_path)
        self.authorization_state = {}

    def step(self, text, *, instrucoes_adicionais=None, history=None):
        pending = self.authorization_state.get(history.conversation_id)
        history.add_user(text)
        if pending is not None:
            self.authorization_state.pop(history.conversation_id, None)
            reply = f"authorization handled: {pending}"
            history.add_assistant({"role": "assistant", "content": reply})
            return reply
        if text == "store tool result":
            history.add_assistant({
                "role": "assistant", "content": "", "tool_calls": [{
                    "id": "call-api-1", "type": "function",
                    "function": {"name": "stub", "arguments": "{}"},
                }],
            })
            history.add_tool_result("call-api-1", "stub", "tool payload")
        reply = f"reply: {text}"
        history.add_assistant({"role": "assistant", "content": reply})
        return reply

    def stream_step_eventos(self, text, *, history=None):
        history.add_user(text)
        history.add_assistant({"role": "assistant", "content": "stream reply"})
        yield "stream reply"

    def stream_step(self, text, *, history=None):
        history.add_user(text)
        history.add_assistant({"role": "assistant", "content": "voice stream reply"})
        yield "voice stream reply"

    def limpar_estado_conversa(self, conversation_id):
        self.authorization_state.pop(conversation_id, None)


class ConversationApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.store = ConversationStore(self.root / "conversations.db")
        self.agent = StubAgent(self.root / "legacy.json")
        self.app = FastAPI()
        self.app.include_router(router_module.router)
        self.client = TestClient(self.app)
        self.patches = [
            patch.object(router_module, "_CONVERSATION_STORE", self.store),
            patch.object(router_module, "get_aila", return_value=self.agent),
            patch.object(router_module, "decidir_acao_conversa", return_value="continuar"),
        ]
        for active_patch in self.patches:
            active_patch.start()
        self.headers = {"Authorization": f"Bearer {AILA_API_TOKEN}"}

    def tearDown(self):
        for active_patch in reversed(self.patches):
            active_patch.stop()
        self.temp_dir.cleanup()

    def test_management_routes_auth_and_crud(self):
        self.assertEqual(self.client.get("/api/conversations").status_code, 401)
        created_response = self.client.post("/api/conversations", headers=self.headers)
        self.assertEqual(created_response.status_code, 200)
        conversation_id = created_response.json()["conversation_id"]

        listing = self.client.get("/api/conversations", headers=self.headers).json()
        self.assertEqual(listing["total"], 1)
        self.assertEqual(listing["conversations"][0]["id"], conversation_id)

        self.store.save_messages(conversation_id, [
            {"role": "user", "content": "one", "extra": {"keep": 1}},
            {"role": "assistant", "content": "two", "tool_calls": [{"id": "x"}]},
        ])
        first_page = self.client.get(
            f"/api/conversations/{conversation_id}?limit=1&offset=0", headers=self.headers
        ).json()
        second_page = self.client.get(
            f"/api/conversations/{conversation_id}?limit=1&offset=1", headers=self.headers
        ).json()
        self.assertTrue(first_page["has_more"])
        self.assertEqual(first_page["messages"][0]["extra"], {"keep": 1})
        self.assertEqual(second_page["messages"][0]["tool_calls"][0]["id"], "x")
        self.assertEqual(first_page["total_messages"], 2)

        renamed = self.client.patch(
            f"/api/conversations/{conversation_id}", headers=self.headers,
            json={"title": "Renamed"},
        )
        self.assertEqual(renamed.json()["conversation"]["title"], "Renamed")
        archived = self.client.post(
            f"/api/conversations/{conversation_id}/archive", headers=self.headers,
        )
        self.assertEqual(archived.json()["conversation"]["status"], "archived")
        self.assertEqual(self.client.get("/api/conversations", headers=self.headers).json()["total"], 0)
        self.assertEqual(self.client.get(
            "/api/conversations?include_archived=true", headers=self.headers
        ).json()["total"], 1)
        self.assertEqual(self.client.delete(
            f"/api/conversations/{conversation_id}", headers=self.headers
        ).status_code, 200)

    def test_chat_creates_continues_and_alternates_conversations(self):
        first = self.client.post(
            "/api/chat", headers=self.headers,
            json={"messages": [{"role": "user", "content": "first turn"}]},
        ).json()
        first_id = first["conversation_id"]
        continued = self.client.post(
            "/api/chat", headers=self.headers,
            json={"conversation_id": first_id,
                  "messages": [{"role": "user", "content": "second turn"}]},
        ).json()
        self.assertEqual(continued["conversation_id"], first_id)

        other = self.client.post(
            "/api/chat", headers=self.headers,
            json={"messages": [{"role": "user", "content": "other conversation"}]},
        ).json()
        self.assertNotEqual(other["conversation_id"], first_id)

        first_messages = self.store.get_messages(first_id)
        other_messages = self.store.get_messages(other["conversation_id"])
        self.assertIn("first turn", [message.get("content") for message in first_messages])
        self.assertIn("second turn", [message.get("content") for message in first_messages])
        self.assertNotIn("other conversation", [message.get("content") for message in first_messages])
        self.assertEqual([message.get("content") for message in other_messages if message["role"] == "user"], ["other conversation"])
        self.assertEqual(self.store.get_conversation(first_id)["title"], "first turn")

    def test_tool_results_are_saved_only_to_selected_conversation(self):
        response = self.client.post(
            "/api/chat", headers=self.headers,
            json={"messages": [{"role": "user", "content": "store tool result"}]},
        ).json()
        messages = self.store.get_messages(response["conversation_id"])
        tool_call = next(message for message in messages if message.get("tool_calls"))
        tool_result = next(message for message in messages if message["role"] == "tool")
        self.assertEqual(tool_call["tool_calls"][0]["id"], tool_result["tool_call_id"])
        self.assertEqual(tool_result["content"], "tool payload")

    def test_authorization_state_is_reached_only_through_its_conversation_id(self):
        first = self.store.create_conversation("authorized")
        second = self.store.create_conversation("other")
        self.agent.authorization_state[first["id"]] = "pending action"
        response = self.client.post(
            "/api/chat", headers=self.headers,
            json={"conversation_id": second["id"],
                  "messages": [{"role": "user", "content": "ordinary turn"}]},
        )
        self.assertEqual(response.json()["resposta"], "reply: ordinary turn")
        self.assertIn(first["id"], self.agent.authorization_state)
        response = self.client.post(
            "/api/chat", headers=self.headers,
            json={"conversation_id": first["id"],
                  "messages": [{"role": "user", "content": "não"}]},
        )
        self.assertIn("pending action", response.json()["resposta"])
        self.assertNotIn(first["id"], self.agent.authorization_state)

    def test_stream_emits_conversation_id_before_tokens(self):
        response = self.client.post(
            "/api/chat/stream", headers=self.headers,
            json={"messages": [{"role": "user", "content": "stream request"}]},
        )
        self.assertEqual(response.status_code, 200)
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        self.assertEqual(events[0]["type"], "conversation")
        conversation_id = events[0]["conversation_id"]
        self.assertEqual(events[1], {"type": "delta", "text": "stream reply"})
        self.assertEqual(events[-2]["type"], "done")
        self.assertEqual(events[-2]["conversation_id"], conversation_id)
        self.assertEqual(self.store.get_messages(conversation_id)[-1]["content"], "stream reply")

    def test_invalid_missing_archived_ids_and_old_payload_shape(self):
        invalid_format = self.client.post(
            "/api/chat", headers=self.headers,
            json={"conversation_id": "bad", "messages": [{"role": "user", "content": "x"}]},
        )
        self.assertEqual(invalid_format.status_code, 422)
        missing = self.client.post(
            "/api/chat", headers=self.headers,
            json={"conversation_id": "a" * 32, "messages": [{"role": "user", "content": "x"}]},
        )
        self.assertEqual(missing.status_code, 404)
        old_contract = self.client.post(
            "/api/chat", headers=self.headers,
            json={"messages": [{"role": "user", "content": "legacy client"}]},
        )
        self.assertEqual(old_contract.status_code, 200)
        self.assertTrue(old_contract.json()["conversation_id"])
        archived = self.store.create_conversation("archived")
        self.store.archive_conversation(archived["id"])
        response = self.client.post(
            "/api/chat", headers=self.headers,
            json={"conversation_id": archived["id"], "messages": [{"role": "user", "content": "x"}]},
        )
        self.assertEqual(response.status_code, 409)

    def test_storage_survives_store_recreation(self):
        response = self.client.post(
            "/api/chat", headers=self.headers,
            json={"messages": [{"role": "user", "content": "persist me"}]},
        ).json()
        reopened = ConversationStore(self.root / "conversations.db")
        with patch.object(router_module, "_CONVERSATION_STORE", reopened):
            recovered = self.client.get(
                f"/api/conversations/{response['conversation_id']}", headers=self.headers
            ).json()
        self.assertIn("persist me", [message.get("content") for message in recovered["messages"]])

    def test_voice_chat_accepts_header_id_and_returns_it(self):
        import api.voice as voice_module

        conversation = self.store.get_or_create_voice_conversation()
        voice_stubs = [
            patch.object(voice_module, "transcrever_audio", return_value="voice words"),
            patch.object(voice_module, "gerar_audio_resposta", return_value=b"audio"),
            patch.object(voice_module, "texto_para_tela", side_effect=lambda text: text),
        ]
        for item in voice_stubs:
            item.start()
        try:
            response = self.client.post(
                "/api/voice/chat", headers={**self.headers, "X-Conversation-ID": conversation["id"]},
                content=b"fake wav",
            )
        finally:
            for item in reversed(voice_stubs):
                item.stop()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["conversation_id"], conversation["id"])
        messages = self.store.get_messages(conversation["id"])
        self.assertIn("voice words", [message.get("content") for message in messages])
        self.assertEqual(self.client.get("/api/conversations", headers=self.headers).json()["total"], 0)

    def test_voice_id_is_durable_resettable_and_rejected_by_text_routes(self):
        text = self.store.create_conversation("text conversation")
        first = self.client.get("/api/voice/conversation", headers=self.headers).json()
        again = self.client.get("/api/voice/conversation", headers=self.headers).json()
        self.assertEqual(first["conversation_id"], again["conversation_id"])
        self.assertEqual(first["conversation"]["modality"], "voice")
        listing = self.client.get("/api/conversations", headers=self.headers).json()
        self.assertEqual(listing["total"], 1)
        self.assertEqual(listing["conversations"][0]["id"], text["id"])
        hidden_from_text = self.client.get(
            f"/api/conversations/{first['conversation_id']}", headers=self.headers
        )
        self.assertEqual(hidden_from_text.status_code, 404)
        reset = self.client.post("/api/voice/conversation/reset", headers=self.headers).json()
        self.assertNotEqual(reset["conversation_id"], first["conversation_id"])
        old = self.store.get_conversation(first["conversation_id"])
        self.assertEqual(old["status"], "archived")
        archived_listing = self.client.get("/api/conversations?include_archived=true", headers=self.headers).json()
        self.assertEqual([row["id"] for row in archived_listing["conversations"]], [text["id"]])
        self.assertEqual(self.client.get("/api/voice/conversation", headers=self.headers).json()["conversation_id"], reset["conversation_id"])

    def test_text_audio_is_transcribed_saved_and_attached_to_the_chat_message(self):
        import api.voice as voice_module

        audio_root = self.root / "voice_messages"
        with patch.object(router_module, "AUDIO_MESSAGES_DIR", audio_root), patch.object(
            voice_module, "transcrever_audio", return_value="palavras reconhecidas"
        ):
            transcription = self.client.post(
                "/api/chat/audio/transcribe",
                headers={
                    **self.headers,
                    "Content-Type": "audio/wav",
                },
                content=b"fake wav bytes",
            )
            self.assertEqual(transcription.status_code, 200)
            uploaded = self.client.post(
                "/api/chat/audio",
                headers={
                    **self.headers,
                    "Content-Type": "audio/webm",
                    "X-Audio-Duration-Ms": "2345",
                },
                content=b"original webm bytes",
            )
            self.assertEqual(uploaded.status_code, 200)
            audio = {
                **uploaded.json()["audio"],
                "transcript": transcription.json()["transcript"],
            }
            self.assertEqual(audio["transcript"], "palavras reconhecidas")
            self.assertEqual(audio["size_bytes"], len(b"original webm bytes"))
            self.assertEqual(audio["duration_ms"], 2345)

            year_month = audio["file"][:6]
            saved_path = audio_root / year_month[:4] / year_month[4:] / audio["file"]
            self.assertEqual(saved_path.read_bytes(), b"original webm bytes")
            self.assertEqual(self.client.get(
                f"/api/chat/audio/{audio['file']}", headers=self.headers
            ).content, b"original webm bytes")
            self.assertEqual(self.client.get(
                f"/api/chat/audio/{audio['file']}"
            ).status_code, 401)

            streamed = self.client.post(
                "/api/chat/stream",
                headers=self.headers,
                json={"messages": [{
                    "role": "user",
                    "content": audio["transcript"],
                    "audio": audio,
                }]},
            )
            self.assertEqual(streamed.status_code, 200)
            events = [
                json.loads(line[6:])
                for line in streamed.text.splitlines()
                if line.startswith("data: ")
            ]
            conversation_id = events[0]["conversation_id"]
            user_message = next(
                message for message in self.store.get_messages(conversation_id)
                if message["role"] == "user"
            )
            self.assertEqual(user_message["audio"], audio)
            self.assertEqual(user_message["content"], audio["transcript"])

    def test_chat_audio_endpoint_rejects_unsupported_mime_and_invalid_file_keys(self):
        unsupported = self.client.post(
            "/api/chat/audio",
            headers={**self.headers, "Content-Type": "audio/mpeg"},
            content=b"audio",
        )
        self.assertEqual(unsupported.status_code, 415)
        invalid_file = self.client.get(
            "/api/chat/audio/../../secret.wav", headers=self.headers
        )
        self.assertIn(invalid_file.status_code, (404, 422))

    def test_text_conversation_id_is_rejected_for_voice(self):
        text = self.store.create_conversation("text")
        import api.voice as voice_module
        with patch.object(voice_module, "transcrever_audio", return_value="heard"):
            response = self.client.post(
                "/api/voice/chat/stream", headers={**self.headers, "X-Conversation-ID": text["id"]}, content=b"audio"
            )
        self.assertEqual(response.status_code, 409)

    def test_voice_stream_route_propagates_id_and_is_protected(self):
        import api.voice as voice_module

        conversation = self.store.get_or_create_voice_conversation()

        async def fake_stream(transcript, *, conversation_id=None):
            yield {"type": "transcript", "text": transcript, "conversation_id": conversation_id}
            yield {"type": "done", "text": "spoken", "conversation_id": conversation_id}

        stubs = [
            patch.object(voice_module, "transcrever_audio", return_value="heard"),
            patch.object(voice_module, "streaming_resposta", side_effect=fake_stream),
        ]
        for item in stubs:
            item.start()
        try:
            response = self.client.post(
                "/api/voice/chat/stream",
                headers={**self.headers, "X-Conversation-ID": conversation["id"]},
                content=b"fake wav",
            )
            unauthorized = self.client.post("/api/voice/chat/stream", content=b"fake wav")
        finally:
            for item in reversed(stubs):
                item.stop()
        self.assertEqual(response.status_code, 200)
        self.assertIn(conversation["id"], response.text)
        self.assertEqual(unauthorized.status_code, 401)

    def test_wakeword_turn_forwards_session_conversation_id(self):
        import api.voice as voice_module
        from api.wakeword import _responder_transcricao

        seen = {}

        async def fake_stream(transcript, **kwargs):
            seen.update(kwargs)
            yield {"type": "done", "text": "ok"}

        queue = asyncio.Queue()
        with patch.object(voice_module, "streaming_resposta", side_effect=fake_stream):
            asyncio.run(_responder_transcricao(
                "recognized", 1, queue, conversation_id="a" * 32,
            ))
        self.assertEqual(seen["conversation_id"], "a" * 32)
        turn_id, event = queue.get_nowait()
        self.assertEqual(turn_id, 1)
        self.assertEqual(event["text"], "ok")


if __name__ == "__main__":
    unittest.main()
