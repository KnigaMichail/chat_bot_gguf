# HK-47 Telegram Bot — Cloud API edition

Telegram bot in the style of HK-47 from Star Wars: KOTOR. This version uses an OpenAI-compatible cloud inference API; no local GGUF model or GPU is required.

## Features

- HK-47 persona and the existing profanity filter.
- OpenAI-compatible model API, configurable through environment variables.
- No application logs containing usernames, author IDs, raw chat IDs, message IDs, message text, prompts, or generated replies.
- Conversation context is kept only in RAM: the latest 30 messages per Telegram discussion.
- Every linked-channel post has its own independent context. A new post starts a new conversation.
- The bot also keeps its autonomous-reply cooldown in RAM. No SQLite database, HMAC key, or persistent disk is required for bot memory.
- A restart clears all conversation context and cooldowns. Pending Telegram updates are skipped at startup.
- In groups the bot normally stays quiet; it responds to direct @mentions and replies to its own messages, with rare autonomous interventions and a per-discussion cooldown.
- Replies remain Telegram replies to the triggering message, preserving linked-channel discussion placement.

## Files

Run commands from `my_bot/`:

```text
bot.py
config.py
conversation.py
local_gpt.py
utils.py
requirements.txt
Dockerfile
Procfile
.env.example
.gitignore
```

## 1. Telegram setup

Create a bot using [@BotFather](https://t.me/BotFather) and save its token as `TG_TOKEN`.

For passive participation in group discussions, Telegram must deliver ordinary group messages to the bot. Review the BotFather privacy-mode setting and group permissions. The bot ignores messages from other bots and currently processes text messages only.

## 2. LLM provider

The client uses the OpenAI-compatible Chat Completions endpoint. Defaults point to OpenRouter, but another compatible provider can be used by changing `LLM_BASE_URL` and `LLM_MODEL`.

Set these environment variables in the hosting dashboard, or in a local untracked `.env` file:

| Variable | Purpose |
|---|---|
| `TG_TOKEN` | Telegram bot token |
| `LLM_API_KEY` | Provider API key |
| `LLM_BASE_URL` | API base URL |
| `LLM_MODEL` | Exact model identifier supported by provider |
| `TEMPERATURE` | Generation temperature |
| `MAX_TOKENS` | Maximum answer tokens |
| `LLM_TIMEOUT` | API timeout in seconds |
| `AUTONOMOUS_REPLY_PROBABILITY` | Chance of unsolicited group intervention per eligible message |
| `AUTONOMOUS_COOLDOWN_SECONDS` | Minimum interval between unsolicited replies in a discussion |

The default model alias `openrouter/free` routes requests among available free models. It is not a guarantee of stable model selection, availability, response quality, or uninterrupted free usage. Free models have rate limits; check the current [OpenRouter free-model catalogue](https://openrouter.ai/collections/free-models) and [pricing/limits](https://openrouter.ai/pricing). For predictable behavior, set `LLM_MODEL` to a specific model available to your account.

## 3. Local run

Python 3.10+ is recommended.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
# Copy .env.example to .env and fill in TG_TOKEN and LLM_API_KEY
python bot.py
```

## 4. Cloud deployment

This is a continuously running polling worker, not a web service. Deploy it as a background worker or a single Docker container.

1. Connect the GitHub repository to a host that supports always-on background workers.
2. Select branch `hk47_bot_tg_gpt_v1`.
3. Set the project/root directory or Docker build context to `my_bot`.
4. Build from the included `Dockerfile` (or install `requirements.txt`).
5. Start command: `python bot.py` (the included `Procfile` also declares this worker).
6. Add the environment variables from section 2.

Run exactly one worker instance for this bot token. Multiple polling processes compete for the same Telegram updates.

**No persistent volume is needed for conversation memory.** The bot does not write chat history to a database or files. The hosting platform still needs to keep the worker running; a sleeping or frequently stopped free service will interrupt replies and clear the in-memory context.

## 5. Privacy and data handling

- The bot does not persist Telegram message text, prompts, generated replies, conversation IDs, or author IDs in its own database.
- Application logs contain operational event types and exception classes only; they do not include usernames, author IDs, raw chat IDs, message IDs, message text, prompts, or responses.
- The latest 30 messages per discussion are held temporarily in process memory and discarded when the process restarts. Old conversations are also evicted after 24 hours of inactivity or when the in-memory conversation limit is reached.
- Recent conversation text is sent to the configured LLM provider to generate replies. It is therefore processed outside your hosting environment and is subject to that provider's data-retention and model-training policies. Do not promise users that message content never leaves your infrastructure.
- Never commit `.env` or provider credentials.

## 6. Group behavior

- Private chats: responds to text messages.
- Groups: responds to direct @mentions and replies to the bot's own messages.
- Groups: may occasionally join an unaddressed discussion. Defaults are 2.5% per eligible message and a 30-minute cooldown per discussion.
- The bot ignores other bots, automatic forwarded channel-post anchors, and non-text messages.
- Replies are sent with Telegram's `reply_to_message_id`, so a response to a comment remains in its corresponding discussion thread.
- Each linked-channel post is treated as a separate discussion. If Telegram does not provide a detectable reply/topic anchor for a group message, that top-level message starts an isolated context rather than reusing another post's history.

## 7. Notes

- `utils.py` retains the existing profanity list and filtering behavior.
- `local_gpt.py` keeps its historical filename to avoid changing the existing import path, but now calls the cloud API.
- No GGUF model file, CUDA, SQLite, persistent disk, or local inference runtime is required.
