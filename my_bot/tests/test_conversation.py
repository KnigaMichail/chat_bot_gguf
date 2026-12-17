import unittest

from conversation import ConversationMemory


class ConversationMemoryTests(unittest.TestCase):
    def test_keeps_only_latest_30_messages(self):
        memory = ConversationMemory(max_messages=30)
        key = ("group", -1001, ("channel_post", 77))

        for index in range(35):
            memory.add_message(key, "user", f"message-{index}")

        prompt = memory.get_prompt(key)
        self.assertNotIn("message-4", prompt)
        self.assertIn("message-5", prompt)
        self.assertIn("message-34", prompt)
        self.assertEqual(len([line for line in prompt.splitlines() if line.startswith("User:")]), 30)

    def test_separate_posts_have_separate_context(self):
        memory = ConversationMemory()
        post_a = ("group", -1001, ("channel_post", 10))
        post_b = ("group", -1001, ("channel_post", 11))

        memory.add_message(post_a, "user", "old post text")
        memory.add_message(post_b, "user", "new post text")

        self.assertIn("old post text", memory.get_prompt(post_a))
        self.assertNotIn("old post text", memory.get_prompt(post_b))
        self.assertIn("new post text", memory.get_prompt(post_b))

    def test_assistant_replies_are_part_of_context(self):
        memory = ConversationMemory()
        key = ("private", 123)
        memory.add_message(key, "user", "hello")
        memory.add_message(key, "assistant", "greetings")
        prompt = memory.get_prompt(key)
        self.assertIn("User: hello", prompt)
        self.assertIn("Assistant: greetings", prompt)

    def test_autonomous_cooldown_is_per_discussion(self):
        memory = ConversationMemory()
        first = ("group", 1, ("channel_post", 1))
        second = ("group", 1, ("channel_post", 2))

        self.assertTrue(memory.can_autonomously_reply(first, 1800))
        memory.mark_autonomous_reply(first)
        self.assertFalse(memory.can_autonomously_reply(first, 1800))
        self.assertTrue(memory.can_autonomously_reply(second, 1800))

    def test_conversation_limit_evicts_oldest(self):
        memory = ConversationMemory(max_conversations=2)
        keys = [("private", number) for number in range(3)]
        for key in keys:
            memory.add_message(key, "user", str(key))

        self.assertEqual(memory.conversation_count(), 2)
        self.assertEqual(memory.get_prompt(keys[0]), "Assistant:")
