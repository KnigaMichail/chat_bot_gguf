import sqlite3
import tempfile
import unittest
from pathlib import Path

import database


class DatabasePrivacyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        database.DB_PATH = self.root / "history.db"
        database.SECRET_PATH = self.root / "secret.key"
        database._SECRET = b"unit-test-secret-material-32-bytes!"

    def tearDown(self):
        self.temp.cleanup()

    def test_conversation_keys_are_stable_and_partitioned(self):
        first = database.make_conversation_key(-100123, 456)
        self.assertEqual(first, database.make_conversation_key(-100123, 456))
        self.assertNotEqual(first, database.make_conversation_key(-100123, 457))
        self.assertNotIn("-100123", first)
        self.assertNotIn("456", first)

    def test_history_is_separated_by_conversation(self):
        database.init_db()
        a = database.make_conversation_key(1, 10)
        b = database.make_conversation_key(1, 11)
        database.add_message(a, "user", "hello A")
        database.add_message(b, "user", "hello B")
        self.assertIn("hello A", database.get_history(a))
        self.assertNotIn("hello B", database.get_history(a))
        self.assertIn("hello B", database.get_history(b))

    def test_legacy_chat_id_schema_is_migrated(self):
        with sqlite3.connect(database.DB_PATH) as conn:
            conn.execute("""
                CREATE TABLE messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER,
                    role TEXT,
                    content TEXT,
                    timestamp DATETIME
                )
            """)
            conn.execute(
                "INSERT INTO messages (chat_id, role, content, timestamp) "
                "VALUES (?, ?, ?, ?)",
                (-100987654321, "user", "legacy message", "2026-01-01T00:00:00"),
            )

        database.init_db()

        with sqlite3.connect(database.DB_PATH) as conn:
            columns = {
                row[1] for row in conn.execute("PRAGMA table_info(messages)")
            }
            row = conn.execute(
                "SELECT conversation_key, role, content FROM messages"
            ).fetchone()

        self.assertNotIn("chat_id", columns)
        self.assertEqual(row[1:], ("user", "legacy message"))
        self.assertNotIn("-100987654321", row[0])


if __name__ == "__main__":
    unittest.main()
