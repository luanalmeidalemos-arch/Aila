import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from memory.conversations import ConversationNotFound, ConversationStore


class ConversationStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.db_path = self.root / "conversations.db"
        self.store = ConversationStore(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_create_independent_conversations(self):
        first = self.store.create_conversation("A")
        second = self.store.create_conversation("B")
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual([item["title"] for item in self.store.list_conversations()], ["B", "A"])

    def test_voice_conversation_is_singleton_and_survives_store_reopen(self):
        first = self.store.get_or_create_voice_conversation()
        self.store.save_messages(first["id"], [{"role": "user", "content": "voice"}])
        reopened = ConversationStore(self.db_path).get_or_create_voice_conversation()
        self.assertEqual(reopened["id"], first["id"])
        self.assertEqual(reopened["message_count"], 1)
        self.assertEqual(self.store.list_conversations(), [])
        self.assertEqual(len(self.store.list_conversations(modality="voice")), 1)

    def test_voice_reset_archives_previous_and_keeps_messages(self):
        previous = self.store.get_or_create_voice_conversation()
        old_messages = [{"role": "tool", "tool_call_id": "c", "name": "search", "content": "result"}]
        self.store.save_messages(previous["id"], old_messages)
        current = self.store.reset_voice_conversation()
        self.assertNotEqual(current["id"], previous["id"])
        self.assertEqual(self.store.get_conversation(previous["id"])["status"], "archived")
        self.assertEqual(self.store.get_messages(previous["id"]), old_messages)
        self.assertEqual(self.store.get_or_create_voice_conversation()["id"], current["id"])
        self.assertEqual(self.store.list_conversations(modality="voice"), [current])

    def test_existing_unclassified_rows_migrate_to_legacy_without_data_loss(self):
        old_path = self.root / "old-schema.db"
        conn = sqlite3.connect(old_path)
        conn.executescript("""
            CREATE TABLE conversations (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
                message_count INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE messages (
                id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL,
                sequence INTEGER NOT NULL, timestamp TEXT NOT NULL, role TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );
            INSERT INTO conversations VALUES ('old-id','Old','c','u','active',1);
            INSERT INTO messages VALUES ('m1','old-id',0,'t','user','{"role":"user","content":"kept"}');
        """)
        conn.close()
        migrated = ConversationStore(old_path)
        self.assertEqual(migrated.get_conversation("old-id")["modality"], "legacy")
        self.assertEqual(migrated.get_messages("old-id"), [{"role": "user", "content": "kept"}])
        self.assertEqual(migrated.list_conversations(), [])

    def test_save_and_recover_complete_messages_in_order_with_tool_fields(self):
        conversation = self.store.create_conversation()
        messages = [
            {"role": "user", "content": "pedido", "custom": {"keep": True}},
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "call-1", "type": "function", "function": {"name": "lookup", "arguments": "{}"}},
            ], "provider_meta": {"x": 1}},
            {"role": "tool", "tool_call_id": "call-1", "name": "lookup", "content": "R" * 40000},
            {"role": "assistant", "content": "final"},
        ]
        self.assertEqual(self.store.save_messages(conversation["id"], messages), 4)
        self.assertEqual(self.store.get_messages(conversation["id"]), messages)

    def test_rename_archive_and_permanent_delete(self):
        conversation = self.store.create_conversation("before")
        renamed = self.store.rename_conversation(conversation["id"], "after")
        self.assertEqual(renamed["title"], "after")
        archived = self.store.archive_conversation(conversation["id"])
        self.assertEqual(archived["status"], "archived")
        self.assertEqual(self.store.list_conversations(), [])
        self.assertEqual(len(self.store.list_conversations(include_archived=True)), 1)
        self.store.save_messages(conversation["id"], [{"role": "user", "content": "persisted"}])
        self.assertTrue(self.store.delete_conversation(conversation["id"]))
        with self.assertRaises(ConversationNotFound):
            self.store.get_messages(conversation["id"])

    def test_activity_and_message_count_are_updated(self):
        conversation = self.store.create_conversation()
        initial = conversation["updated_at"]
        self.store.save_messages(conversation["id"], [{"role": "user", "content": "one"}])
        updated = self.store.get_conversation(conversation["id"])
        self.assertGreaterEqual(updated["updated_at"], initial)
        self.assertEqual(updated["message_count"], 1)
        self.store.save_messages(conversation["id"], [{"role": "assistant", "content": "two"}])
        self.assertEqual(self.store.get_conversation(conversation["id"])["message_count"], 2)

    def test_history_survives_store_reinitialization(self):
        conversation = self.store.create_conversation()
        expected = [{"role": "user", "content": "durable"}]
        self.store.save_messages(conversation["id"], expected)
        reopened = ConversationStore(self.db_path)
        self.assertEqual(reopened.get_messages(conversation["id"]), expected)

    def test_nonexistent_conversation_is_rejected(self):
        with self.assertRaises(ConversationNotFound):
            self.store.save_messages("missing", [{"role": "user", "content": "x"}])

    def test_two_conversations_never_mix_messages(self):
        first = self.store.create_conversation()
        second = self.store.create_conversation()

        def append_many(conversation_id, marker):
            for index in range(20):
                self.store.save_messages(conversation_id, [{"role": "user", "content": f"{marker}-{index}"}])

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(append_many, first["id"], "first"),
                pool.submit(append_many, second["id"], "second"),
            ]
            for future in futures:
                future.result()
        first_messages = self.store.get_messages(first["id"])
        second_messages = self.store.get_messages(second["id"])
        self.assertEqual(len(first_messages), 20)
        self.assertEqual(len(second_messages), 20)
        self.assertTrue(all(message["content"].startswith("first-") for message in first_messages))
        self.assertTrue(all(message["content"].startswith("second-") for message in second_messages))

    def test_migration_backups_imports_without_loss_and_is_idempotent(self):
        source = self.root / "history.json"
        legacy = [
            {"role": "system", "content": "system", "unknown_field": [1, 2]},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c"}]},
            {"role": "tool", "tool_call_id": "c", "name": "search", "content": "Z" * 35000},
        ]
        source.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
        original_bytes = source.read_bytes()

        migrated = self.store.migrate_legacy_history(source)
        self.assertFalse(migrated["already_migrated"])
        backup = Path(migrated["backup_path"])
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.read_bytes(), original_bytes)
        self.assertEqual(source.read_bytes(), original_bytes)
        self.assertEqual(self.store.get_messages(migrated["conversation_id"]), legacy)
        record = self.store.get_conversation(migrated["conversation_id"])
        self.assertEqual(record["title"], "Conversa anterior")
        self.assertEqual(record["message_count"], len(legacy))

        repeated = self.store.migrate_legacy_history(source)
        self.assertTrue(repeated["already_migrated"])
        self.assertEqual(repeated["conversation_id"], migrated["conversation_id"])
        self.assertEqual(len(self.store.list_conversations(modality="legacy")), 1)

    def test_migration_preserves_irregular_message_shapes(self):
        source = self.root / "odd-history.json"
        legacy = [{"role": "custom", "parts": [{"text": "x"}], "metadata": 7}, {"content": None}]
        source.write_text(json.dumps(legacy), encoding="utf-8")
        result = self.store.migrate_legacy_history(source)
        self.assertEqual(self.store.get_messages(result["conversation_id"]), legacy)


if __name__ == "__main__":
    unittest.main()
