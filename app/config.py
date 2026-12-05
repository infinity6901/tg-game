import os
from pathlib import Path

from dotenv import load_dotenv

# real environment variables take priority over the file
load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def env(name, default=None):
    value = os.getenv(name, default)
    if value is None:
        raise RuntimeError(f"Missing environment variable {name}")
    return value


BOT_TOKEN = env("BOT_TOKEN")
PUBLIC_URL = env("PUBLIC_URL", "")
WEBHOOK_SECRET = env("WEBHOOK_SECRET")
TICK_SECRET = env("TICK_SECRET")
DB_HOST = env("DB_HOST", "127.0.0.1")
DB_PORT = int(env("DB_PORT", "3306"))
DB_USER = env("DB_USER", "neel")
DB_PASSWORD = env("DB_PASSWORD")
GEMINI_API_KEY = env("GEMINI_API_KEY")
MODEL_CHEAP = env("MODEL_CHEAP")
MODEL_SMART = env("MODEL_SMART")

SUPPORT_CONTACT = env("SUPPORT_CONTACT", "")  # @username or email

ADMIN_ID = int(env("ADMIN_ID", "0") or 0)  # your numeric Telegram id; 0 disables /update

WORLD_ID = 1
FREE_ACTIONS = 15
REFILL_ACTIONS = 15
REFILL_STARS = 25
REFILL_PAYLOAD = "energy_refill_15"
RATE_SECONDS = 3
TICK_MIN_GAP_MIN = 25
MAX_REP_GAIN = 1   # per talk; stops players sweet-talking their way to secrets
