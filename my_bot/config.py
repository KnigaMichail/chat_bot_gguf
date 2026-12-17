import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

TG_TOKEN = os.getenv("TG_TOKEN", "").strip()

# OpenAI-compatible API. OpenRouter is the default, but any compatible
# provider can be used by changing API_BASE_URL and MODEL.
API_KEY = (
    os.getenv("LLM_API_KEY")
    or os.getenv("OPENROUTER_API_KEY")
    or os.getenv("OPENAI_API_KEY")
    or ""
).strip()
API_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1").strip()
MODEL = os.getenv("LLM_MODEL", "openrouter/free").strip()

TEMPERATURE = float(os.getenv("TEMPERATURE", "0.6"))
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "350"))
REQUEST_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "60"))

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "bot_history.db"
SECRET_PATH = DATA_DIR / "conversation_secret.key"

# Group participation: direct mentions/replies are always handled.
# Autonomous replies are intentionally rare and rate-limited per discussion.
AUTONOMOUS_REPLY_PROBABILITY = float(
    os.getenv("AUTONOMOUS_REPLY_PROBABILITY", "0.025")
)
AUTONOMOUS_COOLDOWN_SECONDS = int(
    os.getenv("AUTONOMOUS_COOLDOWN_SECONDS", "1800")
)

if not 0 <= AUTONOMOUS_REPLY_PROBABILITY <= 1:
    raise ValueError("AUTONOMOUS_REPLY_PROBABILITY must be between 0 and 1")
