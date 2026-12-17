# HK-47 Telegram Bot — Cloud API edition

Telegram bot in the style of HK-47 from Star Wars: KOTOR. This version uses an OpenAI-compatible cloud inference API; no local GGUF model or GPU is required.

## Features

- HK-47 persona and the existing profanity filter.
- OpenAI-compatible model API, configurable through environment variables.
- No application logs containing usernames, author IDs, raw chat IDs, message IDs, message text, prompts, or generated replies.
- SQLite conversation history separated by private chat / Telegram discussion thread.
- Telegram chat/thread identifiers are converted to keyed HMAC-SHA256 digests before storage. Author identifiers are never stored.
- Automatic migration from the old SQLite schema: the legacy raw `chat_id` column is not retained in the migrated table.
- In groups the bot normally stays quiet; it responds to direct @mentions and replies to its own messages, with rare autonomous interventions and a per-thread cooldown.
- Replies remain Telegram replies to the triggering message, preserving linked-channel discussion placement.

## Files

Run commands from `my_bot/`:

```text
bot.py
config.py
database.py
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
| `DATA_DIR` | Persistent directory for SQLite and HMAC secret |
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
2. Select branch `cloud-api-anonymous-chat`.
3. Set the project/root directory or Docker build context to `my_bot`.
4. Build from the included `Dockerfile` (or install `requirements.txt`).
5. Start command: `python bot.py` (the included `Procfile` also declares this worker).
6. Add the environment variables from section 2.
7. Attach persistent storage and set `DATA_DIR` to its mount path, for example `/var/data`.

Run exactly one worker instance for this bot token. Multiple polling processes compete for the same Telegram updates.

**Persistent storage matters.** The database and HMAC secret must survive restarts and redeploys. Without a persistent volume, the host may erase them. On Render, persistent disks are available for paid services/workers and cost extra; see [current pricing](https://render.com/pricing) and [disk documentation](https://render.com/docs/disks). A free sleeping web-service plan is not suitable for an always-on polling worker.

## 5. Privacy and data handling

- Application logs contain operational event types and exception classes only; they do not include usernames, author IDs, raw chat IDs, message IDs, message text, prompts, or responses.
- SQLite stores conversation text so the bot can maintain context. Users may include personal information in those messages, so the database still needs protection.
- SQLite stores only keyed HMAC digests as conversation partition identifiers, not raw Telegram chat/thread IDs. The HMAC secret is saved in `DATA_DIR/conversation_secret.key`.
- Keep `DATA_DIR` persistent and private. Losing the HMAC secret changes conversation keys and makes existing history inaccessible under its former partitions.
- The previous database schema is migrated automatically at startup; raw `chat_id` values are not copied into the new table.
- Recent conversation text is sent to the configured LLM provider to generate replies. It is therefore processed outside your hosting environment and is subject to that provider's data-retention and model-training policies. Do not promise users that message content never leaves your infrastructure.
- Never commit `.env`, `*.key`, `*.db`, or logs. The included `.gitignore` excludes them for future commits; it does not erase files already present in Git history.

## 6. Group behavior

- Private chats: responds to text messages.
- Groups: responds to direct @mentions and replies to the bot's own messages.
- Groups: may occasionally join an unaddressed discussion. Defaults are 2.5% per eligible message and a 30-minute cooldown per discussion.
- The bot ignores other bots and non-text messages.
- Replies are sent with Telegram's `reply_to_message_id`, so a response to a comment remains in its corresponding discussion thread.

## 7. Notes

- `utils.py` retains the existing profanity list and filtering behavior.
- `local_gpt.py` keeps its historical filename to avoid changing the existing import path, but now calls the cloud API.
- No GGUF model file, CUDA, or local inference runtime is required.
