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
from database import (
    add_message,
    can_autonomously_reply,
    get_history,
    init_db,
    make_conversation_key,
    mark_autonomous_reply,
)
from utils import contains_bad_words, safe_ask

if not TG_TOKEN:
    raise RuntimeError("TG_TOKEN is not configured")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger("hk47")

init_db()
bot = telebot.TeleBot(TG_TOKEN, threaded=True)
BOT_USERNAME = (bot.get_me().username or "").lower()


def _discussion_root(message):
    """Find the linked channel post that anchors a Telegram discussion thread."""
    current = message
    root_id = getattr(message, "message_thread_id", None)

    for _ in range(20):
        parent = getattr(current, "reply_to_message", None)
        if parent is None:
            # Keep Telegram's message_thread_id when the current message is
            # already a top-level reply in a linked-channel discussion.
            if root_id is None:
                root_id = getattr(current, "message_id", None)
            break

        if (
            getattr(parent, "forward_origin", None) is not None
            or getattr(parent, "forward_from_chat", None) is not None
        ):
            root_id = parent.message_id
            break

        if root_id is None:
            root_id = parent.message_id
        current = parent

    return root_id


def _is_direct_address(message):
    if message.chat.type == "private":
        return True

    text = (message.text or message.caption or "").lower()
    if BOT_USERNAME and f"@{BOT_USERNAME}" in text:
        return True

    if message.reply_to_message:
        replied = message.reply_to_message
        if replied.from_user and replied.from_user.is_bot:
            replied_username = (replied.from_user.username or "").lower()
            if replied_username == BOT_USERNAME:
                return True

    return False


def _should_answer(message, conversation_key):
    if message.chat.type == "private":
        return True
    if _is_direct_address(message):
        return True

    # Occasional unsolicited participation in group discussions.
    if not can_autonomously_reply(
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

    # The key is a keyed digest of the chat + discussion root. No author ID,
    # username, raw chat ID, or message text is written to application logs.
    root_id = _discussion_root(message)
    conversation_key = make_conversation_key(message.chat.id, root_id)

    if not _should_answer(message, conversation_key):
        return

    if contains_bad_words(message.text):
        bot.send_message(
            chat_id=message.chat.id,
            text="[Возражение] Ваши органические выделения речи нарушают "
                 "мои протоколы этикета. Соблюдайте правила, мешок с костями.",
            reply_to_message_id=message.message_id,
        )
        return

    add_message(conversation_key, "user", message.text)
    thinking_msg = None

    try:
        thinking_msg = bot.send_message(
            chat_id=message.chat.id,
            text="🤨",
            reply_to_message_id=message.message_id,
        )
        prompt = get_history(conversation_key, limit=10)
        answer = safe_ask(prompt)
        if not answer or not answer.strip():
            answer = "[Ошибка] Я не могу сформулировать ответ."

        add_message(conversation_key, "assistant", answer)
        bot.send_message(
            chat_id=message.chat.id,
            text=answer[:4000],
            reply_to_message_id=message.message_id,
        )

        if message.chat.type != "private" and not _is_direct_address(message):
            mark_autonomous_reply(conversation_key)

    except ApiTelegramException as exc:
        # Telegram errors can contain request details; do not dump them.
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
