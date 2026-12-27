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

هیچ فایلی را دستی آپلود نکنید. این یک دستور را روی VPS اجرا کنید؛ نصب‌کننده شاخه همین پروژه را مستقیماً از GitHub دریافت می‌کند، وابستگی‌ها را نصب می‌کند، کاربر سرویس محدود و محیط مجازی می‌سازد، اطلاعات لازم را از شما می‌گیرد، `.env` را امن ایجاد و سرویس systemd را فعال می‌کند:

```bash
curl -fsSL https://github.com/PersianGulf00/-COINVEXI/raw/refs/heads/arena/d4eb2d74-coinvexi/install.sh | sudo bash
```

فقط توکن BotFather و شناسه عددی ادمین را در ورودی‌های تعاملی وارد کنید؛ این اطلاعات داخل فرمان یا تاریخچه شل قرار نمی‌گیرند.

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

## پنل وب مالک

نصب‌کننده نسخه‌ی وب مالک را هم به‌صورت سرویس مستقل اجرا می‌کند (`coinvexishop-web`)، رمز اختصاصی و ایمیل گواهی HTTPS را می‌گیرد، Nginx reverse proxy و گواهی Let's Encrypt را برای دامنه تنظیم می‌کند و در ارتقا `.env` را حفظ می‌کند. پیش از اجرا، رکورد DNS دامنه باید به IP همین سرور اشاره کند و در فایروال ارائه‌دهنده پورت‌های 80 و 443 باز باشند؛ نصب‌کننده برای دامنه‌ی پیش‌فرض `vortexnett.shop` تنظیم می‌کند. `WEB_ADMIN_SECRET` به‌صورت تصادفی ساخته می‌شود و پورت برنامه پشت Nginx می‌ماند. پنل شامل نمای کلی سفارش‌ها/آمار، ویرایش محتوای ربات، تنظیم محصولات و ساخت چیدمان Reply Keyboard با drag-and-drop است. در صفحه‌ی چیدمان می‌توانید دکمه‌ها را بکشید، در ردیف مستقل رها کنید یا روی ردیف تک‌دکمه بیندازید تا کنار هم قرار گیرند؛ موقعیت چپ/راست در ترتیب رهاسازی حفظ می‌شود. دکمه‌ی ذخیره تنظیمات را روی دیتابیس مشترک ربات اعمال می‌کند. ثبت Custom Emoji متحرک همچنان باید از پیام واقعی تلگرام انجام شود تا entity و شناسه‌ی معتبر تلگرام استخراج شوند؛ وب‌پنل به‌تنهایی قادر به ساخت Custom Emoji نیست. دکمه‌های منوی پایین Reply Keyboard رنگ/آیکن اختصاصی هر دکمه دارند؛ همه‌ی دکمه‌های داخل پیام (InlineKeyboard) نیز یک رنگ و آیکن سراسری قابل تنظیم از پنل وب می‌گیرند. ثبت آیکن سراسری با دستور ادمین `/buttonemoji` و فرستادن پیام دارای Custom Emoji انجام می‌شود؛ اگر Telegram آیکن را نپذیرد، ارسال با رنگ و بدون آیکن به‌صورت fallback انجام می‌شود. به‌روزرسانی aiogram به شاخه‌ی 3.25 برای Bot API دکمه‌ها لازم است.

در نصب جدید، کاربر اول قوانین را می‌پذیرد و شماره‌ی خودش را با Telegram Contact می‌فرستد؛ فقط شماره‌ی موبایل ایران پذیرفته می‌شود و این سطح اجازه‌ی شارژ ریالی می‌دهد، نه برداشت. پس از احراز سطح ۱، کاربر می‌تواند برای سطح ۲ عکس کارت با شماره کامل، CVV2 و انقضای پوشانده‌شده (فقط نام و چهار رقم آخر آشکار) ارسال کند. عکس از طریق Telegram برای `ADMIN_IDS` فرستاده می‌شود و در دیتابیس سرور ذخیره نمی‌شود؛ پیام عکس در گفتگوهای ادمین‌ها ممکن است باقی بماند. تأیید/رد از دکمه‌ی همان پیام انجام می‌شود. سطح ۲ درخواست برداشت دستی را باز می‌کند؛ مبلغ درخواست تا بررسی رزرو و در رد آزاد می‌شود. پرداخت بانکی خودکار انجام نمی‌شود.

نرخ TON/TRX و USDT/IRR ابتدا از feed عمومی بازار صرافی تبدیل (`api-web.tabdeal.org/r/plots/currencies/dynamic-info/`) دریافت می‌شود. فیلد IRT فید تبدیل با واحد تومان است، بنابراین برای ذخیره/نمایش ریال در ۱۰ ضرب می‌شود. اگر feed تبدیل در دسترس نباشد، نوبیتکس fallback است. مقدار TON قیمت‌گذاری استارز و پرمیوم از صفحه‌های رسمی Fragment خوانده و در نرخ لحظه‌ای TON/IRR ضرب می‌شود. قیمت‌ها هر چهار دقیقه بروزرسانی می‌شوند و در خطای سرویس آخرین نرخ سالم حفظ می‌شود. همه مبالغ کیف پول، سفارش‌ها و قیمت‌های نمایش‌داده‌شده بر حسب ریال هستند و مبلغ سفارش هنگام ثبت ثابت می‌ماند. پنل `/admin` دکمه‌ای است و مدیریت نرخ، کاربران، پیام همگانی، تیکت‌ها و ۱۵ دکمه‌ی پایین ربات را دارد. از بخش «دکمه‌های منوی پایین» عنوان، نمایش/مخفی‌بودن و رنگ (آبی/سبز/قرمز/پیش‌فرض) هر دکمه را تنظیم کن؛ کاربران برای دریافت چینش تازه `/start` می‌زنند. هنگام فرستادن عنوان، اگر در همان پیام Custom Emoji متحرک بگذاری، شناسه از entity تلگرام خودکار استخراج و به‌عنوان آیکن دکمه ثبت می‌شود؛ نیازی به واردکردن دستی ID یا فرستادن در بخش جدا نیست. رنگ و آیکن نیازمند Bot API 9.4+ و کلاینت جدید تلگرام‌اند؛ آیکن Custom Emoji هم تابع مجوز Premium/نام کاربری‌های خریداری‌شده‌ی ربات است. هیچ تراکنش یا تحویل بلاکچینی خودکار انجام نمی‌شود.
