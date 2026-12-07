
import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


BOT_TOKEN = os.getenv(
    "BALE_BOT_TOKEN", ""
).strip()

ADMIN_ID = int(
    os.getenv("ADMIN_ID", "0")
)

STORE_DB_PATH = Path(
    os.getenv("STORE_DB_PATH", "")
).expanduser()

POLLING_TIMEOUT = int(
    os.getenv("POLLING_TIMEOUT", "30")
)

if not BOT_TOKEN:
    raise RuntimeError("توکن ربات تنظیم نشده است.")

if ADMIN_ID <= 0:
    raise RuntimeError("شناسه مدیر معتبر نیست.")

if not STORE_DB_PATH.is_file():
    raise RuntimeError(
        f"فایل پایگاه داده پیدا نشد: {STORE_DB_PATH}"
    )

if not 1 <= POLLING_TIMEOUT <= 50:
    raise RuntimeError(
        "POLLING_TIMEOUT باید بین 1 و 50 باشد."
    )
