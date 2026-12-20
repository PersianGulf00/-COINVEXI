import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: set[int]
    database_path: str
    price_interval: int
    price_api_url: str
    support_username: str


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "123456:replace-me":
        raise RuntimeError("BOT_TOKEN را در فایل .env تنظیم کنید")
    ids = {int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
    if not ids:
        raise RuntimeError("حداقل یک شناسه عددی در ADMIN_IDS لازم است")
    return Config(token, ids, os.getenv("DATABASE_PATH", "data/coinvexi.sqlite3"),
                  max(60, int(os.getenv("PRICE_INTERVAL_SECONDS", "240"))),
                  os.getenv("PRICE_API_URL", "https://api.coingecko.com/api/v3/simple/price"),
                  os.getenv("SUPPORT_USERNAME", ""))
