from collections import OrderedDict, deque
from threading import RLock
import time


class ConversationMemory:
    """Bounded, process-local chat context. Nothing is written to disk."""

    def __init__(self, max_messages=30, max_conversations=100, ttl_seconds=86400):
        if max_messages < 1 or max_conversations < 1 or ttl_seconds < 1:
            raise ValueError("Memory limits must be positive")
        self.max_messages = max_messages
        self.max_conversations = max_conversations
        self.ttl_seconds = ttl_seconds
        self._conversations = OrderedDict()
        self._lock = RLock()

    def _prune(self, now):
        expired = [
            key for key, state in self._conversations.items()
            if now - state["touched_at"] > self.ttl_seconds
        ]
        for key in expired:
            self._conversations.pop(key, None)

        while len(self._conversations) > self.max_conversations:
            self._conversations.popitem(last=False)

    def _get_state(self, conversation_key, now):
        self._prune(now)
        state = self._conversations.get(conversation_key)
        if state is None:
            state = {
                "messages": deque(maxlen=self.max_messages),
                "touched_at": now,
                "last_autonomous_reply": None,
            }
            self._conversations[conversation_key] = state
        else:
            state["touched_at"] = now
            self._conversations.move_to_end(conversation_key)
        return state

    def add_message(self, conversation_key, role, content):
        if role not in ("user", "assistant"):
            raise ValueError("role must be 'user' or 'assistant'")
        with self._lock:
            state = self._get_state(conversation_key, time.monotonic())
            state["messages"].append((role, content))

    def get_prompt(self, conversation_key):
        with self._lock:
            state = self._get_state(conversation_key, time.monotonic())
            lines = [
                f"{'User' if role == 'user' else 'Assistant'}: {content}"
                for role, content in state["messages"]
            ]
        return "\n".join(lines + ["Assistant:"])

    def can_autonomously_reply(self, conversation_key, cooldown_seconds):
        with self._lock:
            state = self._get_state(conversation_key, time.monotonic())
            last_reply = state["last_autonomous_reply"]
            return last_reply is None or (
                time.monotonic() - last_reply >= cooldown_seconds
            )

    def mark_autonomous_reply(self, conversation_key):
        with self._lock:
            state = self._get_state(conversation_key, time.monotonic())
            state["last_autonomous_reply"] = time.monotonic()

    def conversation_count(self):
        with self._lock:
            self._prune(time.monotonic())
            return len(self._conversations)
