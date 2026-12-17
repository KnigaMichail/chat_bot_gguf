import logging
import random
import time

import telebot
from telebot.apihelper import ApiTelegramException

from config import (
    AUTONOMOUS_COOLDOWN_SECONDS,
    AUTONOMOUS_REPLY_PROBABILITY,
    TG_TOKEN,
)
from conversation import ConversationMemory
from utils import contains_bad_words, safe_ask

if not TG_TOKEN:
    raise RuntimeError("TG_TOKEN is not configured")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger("hk47")

# Context and cooldowns exist only in RAM. A restart intentionally clears them.
memory = ConversationMemory(max_messages=30, max_conversations=100, ttl_seconds=86400)
bot = telebot.TeleBot(TG_TOKEN, threaded=True)
BOT_USERNAME = (bot.get_me().username or "").lower()


def _discussion_root(message):
    """Identify the Telegram post/topic that anchors this discussion.

    Linked-channel comments are grouped by their automatic-forward message.
    Forum topics use message_thread_id. Ordinary reply chains use their oldest
    available parent. An unthreaded group message starts its own context so
    unrelated channel posts can never inherit a shared group-wide history.
    """
    thread_id = getattr(message, "message_thread_id", None)
    if thread_id is not None:
        return ("topic", thread_id)

    current = message
    oldest_parent_id = None
    for _ in range(100):
        parent = getattr(current, "reply_to_message", None)
        if parent is None:
            break

        if (
            getattr(parent, "is_automatic_forward", False)
            or getattr(parent, "forward_origin", None) is not None
            or getattr(parent, "forward_from_chat", None) is not None
        ):
            return ("channel_post", parent.message_id)

        oldest_parent_id = parent.message_id
        current = parent

    if oldest_parent_id is not None:
        return ("reply_chain", oldest_parent_id)

    # A top-level group message is an isolated conversation unless replies
    # attach to it. This is safer than carrying context between unrelated posts.
    return ("message", message.message_id)


def _conversation_key(message):
    if message.chat.type == "private":
        return ("private", message.chat.id)
    return ("group", message.chat.id, _discussion_root(message))


def _is_channel_forward(message):
    return bool(getattr(message, "is_automatic_forward", False))


def _is_direct_address(message):
    if message.chat.type == "private":
        return True

    text = (message.text or message.caption or "").lower()
    if BOT_USERNAME and f"@{BOT_USERNAME}" in text:
        return True

    replied = message.reply_to_message
    if replied and replied.from_user and replied.from_user.is_bot:
        replied_username = (replied.from_user.username or "").lower()
        return replied_username == BOT_USERNAME

    return False


def _should_answer(message, conversation_key):
    if message.chat.type == "private" or _is_direct_address(message):
        return True

    if not memory.can_autonomously_reply(
        conversation_key, AUTONOMOUS_COOLDOWN_SECONDS
    ):
        return False
    return random.random() < AUTONOMOUS_REPLY_PROBABILITY


@bot.message_handler(commands=["start"])
def welcome(message):
    bot.send_message(
        message.chat.id,
        "[Пояснение] Я HK-47. Мои логические системы активированы.\n\n"
        "[Утверждение] Я готов к работе в личных каналах связи и комментариях.\n\n"
        "[Запрос] Каковы будут ваши приказы, Хозяин?",
    )


@bot.message_handler(
    content_types=["text"],
    func=lambda message: True,
)
def chat_with_gpt(message):
    if not message.text or not message.text.strip():
        return
    if message.from_user and message.from_user.is_bot:
        return
    # The automatic copy of a channel post is only a discussion anchor.
    if _is_channel_forward(message):
        return

    conversation_key = _conversation_key(message)

    if contains_bad_words(message.text):
        if _is_direct_address(message) or message.chat.type == "private":
            bot.send_message(
                chat_id=message.chat.id,
                text="[Возражение] Ваши органические выделения речи нарушают "
                     "мои протоколы этикета. Соблюдайте правила, мешок с костями.",
                reply_to_message_id=message.message_id,
            )
        return

    # Every human text message contributes to the current post's context,
    # even when HK-47 chooses not to answer it.
    memory.add_message(conversation_key, "user", message.text)

    if not _should_answer(message, conversation_key):
        return

    thinking_msg = None
    try:
        thinking_msg = bot.send_message(
            chat_id=message.chat.id,
            text="🤨",
            reply_to_message_id=message.message_id,
        )
        prompt = memory.get_prompt(conversation_key)
        answer = safe_ask(prompt)
        if not answer or not answer.strip():
            answer = "[Ошибка] Я не могу сформулировать ответ."

        memory.add_message(conversation_key, "assistant", answer)
        bot.send_message(
            chat_id=message.chat.id,
            text=answer[:4000],
            reply_to_message_id=message.message_id,
        )

        if message.chat.type != "private" and not _is_direct_address(message):
            memory.mark_autonomous_reply(conversation_key)

    except ApiTelegramException as exc:
        log.error("Telegram API request failed (%s)", type(exc).__name__)
    except Exception as exc:
        log.error("Message processing failed (%s)", type(exc).__name__)
        try:
            bot.send_message(
                chat_id=message.chat.id,
                text="[Ошибка] Мои логические цепи временно перегружены.",
                reply_to_message_id=message.message_id,
            )
        except Exception:
            log.error("Could not send fallback reply")
    finally:
        if thinking_msg is not None:
            try:
                bot.delete_message(
                    chat_id=message.chat.id,
                    message_id=thinking_msg.message_id,
                )
            except Exception:
                pass


if __name__ == "__main__":
    log.info("HK-47 online; polling started")
    while True:
        try:
            bot.infinity_polling(
                skip_pending=True,
                timeout=30,
                long_polling_timeout=30,
                allowed_updates=["message"],
            )
        except Exception as exc:
            log.error("Polling stopped (%s); retrying shortly", type(exc).__name__)
            time.sleep(5)
