import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timezone

from config import DB_PATH, SECRET_PATH

DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def _load_secret():
    SECRET_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        secret = SECRET_PATH.read_bytes()
        if len(secret) >= 32:
            return secret
    except FileNotFoundError:
        pass

    secret = secrets.token_bytes(32)
    try:
        with SECRET_PATH.open("xb") as file:
            file.write(secret)
    except FileExistsError:
        secret = SECRET_PATH.read_bytes()
    return secret


_SECRET = _load_secret()


def make_conversation_key(chat_id, thread_id=None):
    """Return a stable HMAC identifier; raw Telegram chat/message IDs are never stored."""
    raw = f"{chat_id}:{thread_id if thread_id is not None else 'main'}".encode("utf-8")
    return hmac.new(_SECRET, raw, hashlib.sha256).hexdigest()


def _connect():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def init_db():
    with _connect() as conn:
        columns = conn.execute("PRAGMA table_info(messages)").fetchall()
        if columns:
            names = {column[1] for column in columns}
            if "conversation_key" not in names:
                # Migrate the previous schema. The old chat_id is converted to
                # a keyed digest and is not copied into the new database.
                conn.execute("ALTER TABLE messages RENAME TO messages_legacy")
                conn.execute("""
                    CREATE TABLE messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        conversation_key TEXT NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        timestamp TEXT NOT NULL
                    )
                """)
                legacy = conn.execute(
                    "SELECT chat_id, role, content, timestamp FROM messages_legacy "
                    "ORDER BY id"
                ).fetchall()
                conn.executemany(
                    "INSERT INTO messages (conversation_key, role, content, timestamp) "
                    "VALUES (?, ?, ?, ?)",
                    [
                        (make_conversation_key(row[0]), row[1], row[2], row[3])
                        for row in legacy
                    ],
                )
                conn.execute("DROP TABLE messages_legacy")
                # Force deleted legacy rows out of the SQLite WAL and rebuild
                # the database file so the former raw chat_id column is not
                # left behind in free pages.
                conn.commit()
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                conn.execute("VACUUM")
        else:
            conn.execute("""
                CREATE TABLE messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_key TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                )
            """)

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_conversation "
            "ON messages(conversation_key, id)"
        )
        conn.execute("""
            CREATE TABLE IF NOT EXISTS activity (
                conversation_key TEXT PRIMARY KEY,
                last_autonomous_at TEXT
            )
        """)


def add_message(conversation_key, role, content):
    with _connect() as conn:
        conn.execute(
            "INSERT INTO messages (conversation_key, role, content, timestamp) "
            "VALUES (?, ?, ?, ?)",
            (
                conversation_key,
                role,
                content,
                datetime.now(timezone.utc).isoformat(),
            ),
        )


def get_history(conversation_key, limit=10):
    with _connect() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages "
            "WHERE conversation_key = ? ORDER BY id DESC LIMIT ?",
            (conversation_key, limit),
        ).fetchall()

    lines = [
        f"{'User' if role == 'user' else 'Assistant'}: {content}"
        for role, content in reversed(rows)
    ]
    return "\n".join(lines + ["Assistant:"])


def can_autonomously_reply(conversation_key, cooldown_seconds):
    with _connect() as conn:
        row = conn.execute(
            "SELECT last_autonomous_at FROM activity WHERE conversation_key = ?",
            (conversation_key,),
        ).fetchone()

    if not row or not row[0]:
        return True
    try:
        last = datetime.fromisoformat(row[0])
        elapsed = (datetime.now(timezone.utc) - last).total_seconds()
        return elapsed >= cooldown_seconds
    except (TypeError, ValueError):
        return True


def mark_autonomous_reply(conversation_key):
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO activity (conversation_key, last_autonomous_at) VALUES (?, ?) "
            "ON CONFLICT(conversation_key) DO UPDATE SET "
            "last_autonomous_at=excluded.last_autonomous_at",
            (conversation_key, now),
        )
