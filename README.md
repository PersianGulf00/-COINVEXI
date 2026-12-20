# COINVEXISHOP

ربات فروشگاهی تلگرامی فارسی با aiogram 3، SQLite/aiosqlite و بررسی دستی سفارش‌ها. خرید/فروش/شارژ خودکار روی بلاکچین انجام نمی‌شود. قیمت ارزها از CoinGecko دریافت می‌شود و در صورت خطا آخرین قیمت ذخیره‌شده حفظ خواهد شد.

## ساختار

```text
bot/
  main.py                 راه‌اندازی ربات و task قیمت
  config.py               تنظیمات محیطی
  database/db.py          ساخت Schema و عملیات اتمیک دیتابیس
  services/price_service.py قیمت و fallback
  handlers/               user, wallet, orders, sell_crypto, tickets, admin
  keyboards/common.py     کیبوردهای کاربر و ادمین
  states/__init__.py      وضعیت‌های FSM
requirements.txt
.env.example
```

## Schema دیتابیس

- `users`: شناسه تلگرام، نام کاربری، نام، زمان ایجاد، موجودی با قید non-negative و وضعیت مسدودی.
- `transactions`: دفتر کل تغییرات کیف پول، مانده بعد عملیات، مرجع/دلیل و تاریخ.
- `prices`: قیمت cache شده، زمان بروزرسانی، markup، fee، override و کلیدهای فعال بودن خرید/فروش.
- `orders`: سفارش خرید/فروش/شارژ با مبلغ و قیمت واحد فریز شده، روش پرداخت، توضیحات، وضعیت و ممیزی ادمین.
- `tickets`, `ticket_messages`: وضعیت تیکت و متن/شناسه فایل پیام‌ها.
- `settings`: تنظیمات قابل توسعه کلید-مقدار.

تمام تغییرات موجودی با `BEGIN IMMEDIATE`، بررسی وضعیت درخواست، و درج دفترکل در همان تراکنش SQLite انجام می‌شوند؛ تکرار کلیک تایید، درخواست را دوباره اعمال نمی‌کند.

## نصب خودکار کامل روی VPS لینوکس

ابتدا پروژه را به سرور منتقل کنید (مثلاً با `git clone` یا `scp`) و در ریشه پروژه اجرا کنید. اسکریپت نصب، وابستگی‌های سیستم و Python را نصب می‌کند، کاربر سرویس محدود می‌سازد، محیط مجازی ایجاد می‌کند، توکن و شناسه ادمین را می‌پرسد، فایل `.env` امن ایجاد کرده و systemd را فعال می‌کند:

```bash
sudo bash install.sh
```

برای تغییر مسیر یا نام کاربر سرویس:

```bash
sudo INSTALL_DIR=/srv/coinvexishop SERVICE_USER=coinvexi bash install.sh
```

لاگ و کنترل سرویس:

```bash
sudo systemctl status coinvexishop
sudo journalctl -u coinvexishop -f
sudo systemctl restart coinvexishop
```

نصب دستی نیز امکان‌پذیر است:

```bash
sudo apt update && sudo apt install -y python3 python3-venv
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # توکن و ADMIN_IDS را تنظیم کنید
python -m bot.main
```

برای اجرای پایدار، سرویس systemd بسازید (به جای `coinshop` نام کاربر لینوکس خود را قرار دهید):

```ini
# /etc/systemd/system/coinvexishop.service
[Unit]
Description=COINVEXISHOP Telegram bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=coinshop
WorkingDirectory=/opt/coinvexishop
EnvironmentFile=/opt/coinvexishop/.env
ExecStart=/opt/coinvexishop/.venv/bin/python -m bot.main
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now coinvexishop
sudo journalctl -u coinvexishop -f
```

## فرمان‌های ادمین

`ADMIN_IDS` تنها مرجع دسترسی ادمین است. در ربات `/admin` فهرست فرمان‌ها را می‌بینید: جستجوی کاربر `/user ID`، اصلاح اتمیک کیف پول `/balance ID DELTA دلیل`، مسدودسازی `/block ID` و `/unblock ID`، قیمت دستی یا پاک‌کردن override با مقدار صفر `/price SYMBOL VALUE`، درصدهای نرخ `/rates SYMBOL MARKUP FEE`، روشن/خاموش‌کردن فروش یا خرید `/toggle SYMBOL buy|sell on|off`، تنظیم `support_username` و `welcome` و `rules` و `payment_info` با `/setting KEY VALUE`، پاسخ و بستن تیکت با `/reply ID TEXT` و `/close ID`، و پیام همگانی با `/broadcast TEXT`.

قیمت رمزارز از CoinGecko با fallback به قیمت ذخیره‌شده بروزرسانی می‌شود؛ در تست/محیط محدود قیمت یا نرخ دستی را تنظیم کنید. کیف پول داخلی بر حسب USDT است. این ربات پرداخت، ارسال ارز یا تحویل محصول را خودکار انجام نمی‌دهد.
