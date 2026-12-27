#!/usr/bin/env bash
set -Eeuo pipefail

# Run from the project directory as root: bash install.sh
APP_NAME="coinvexishop"
INSTALL_DIR="${INSTALL_DIR:-/opt/coinvexishop}"
SERVICE_USER="${SERVICE_USER:-coinvexi}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
SOURCE_REPO="${SOURCE_REPO:-https://github.com/PersianGulf00/-COINVEXI.git}"
SOURCE_REF="${SOURCE_REF:-arena/d4eb2d74-coinvexi}"

if [[ "${EUID}" -ne 0 ]]; then echo "این نصب‌کننده را با sudo اجرا کنید." >&2; exit 1; fi

# Supports direct bootstrap via curl | sudo bash: fetch this branch automatically.
SOURCE_DIR="$PWD"
if [[ "${1:-}" == "--update" || ! -f "bot/main.py" || ! -f requirements.txt ]]; then
  if ! command -v git >/dev/null; then apt-get update; apt-get install -y git; fi
  TMP_SOURCE="$(mktemp -d)"
  trap 'rm -rf "$TMP_SOURCE"' EXIT
  git clone --depth 1 --branch "$SOURCE_REF" "$SOURCE_REPO" "$TMP_SOURCE/project"
  SOURCE_DIR="$TMP_SOURCE/project"
fi
if [[ ! -f "$SOURCE_DIR/bot/main.py" || ! -f "$SOURCE_DIR/requirements.txt" ]]; then echo "دانلود پروژه کامل نشد؛ پوشه پروژه معتبر نیست." >&2; exit 1; fi

# Non-interactive code-only upgrade. The existing .env and database are never replaced.
if [[ "${1:-}" == "--update" ]]; then
  [[ -f "$INSTALL_DIR/.env" ]] || { echo "نصب قبلی در $INSTALL_DIR پیدا نشد؛ برای نصب اولیه install.sh را بدون --update اجرا کنید." >&2; exit 1; }
  [[ -d "$INSTALL_DIR/.venv" ]] || { echo "محیط مجازی نصب قبلی پیدا نشد: $INSTALL_DIR/.venv" >&2; exit 1; }
  id "$SERVICE_USER" >/dev/null 2>&1 || { echo "کاربر سرویس پیدا نشد: $SERVICE_USER" >&2; exit 1; }
  install -d -o "$SERVICE_USER" -g "$SERVICE_USER" "$INSTALL_DIR" "$INSTALL_DIR/data"
  tar -C "$SOURCE_DIR" --exclude='./.git' --exclude='./.env' --exclude='./.venv' --exclude='./venv' --exclude='./data' --exclude='*/__pycache__' --exclude='./__pycache__' -cf - . | tar -xf - -C "$INSTALL_DIR"
  chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"
  "$INSTALL_DIR/.venv/bin/pip" install -r "$INSTALL_DIR/requirements.txt"
  systemctl restart "${APP_NAME}.service"
  if systemctl list-unit-files "${APP_NAME}-web.service" --no-legend | grep -q .; then systemctl restart "${APP_NAME}-web.service"; fi
  systemctl --no-pager --full status "${APP_NAME}.service"
  echo "به‌روزرسانی کد کامل شد؛ فایل .env و دیتابیس حفظ شدند."
  exit 0
fi

# Preserve existing credentials on upgrades: no token/admin re-entry after first install.
read_env_value() {
  local key="$1" file="$INSTALL_DIR/.env"
  [[ -r "$file" ]] || return 0
  awk -F= -v key="$key" '$1 == key { sub(/^[^=]*=/, ""); print; exit }' "$file"
  return 0
}
read_tty() {
  local name="$1" prompt="$2" secret="${3:-}"
  if [[ ! -r /dev/tty ]]; then echo "ورودی تعاملی در دسترس نیست؛ از SSH واقعی با TTY اجرا کنید یا مقدار را در environment بدهید." >&2; exit 1; fi
  if [[ "$secret" == secret ]]; then
    IFS= read -r -s -p "$prompt" REPLY </dev/tty || { echo "خواندن ورودی ناموفق بود." >&2; exit 1; }
    printf '\n' >/dev/tty
  else
    IFS= read -r -p "$prompt" REPLY </dev/tty || { echo "خواندن ورودی ناموفق بود." >&2; exit 1; }
  fi
  printf -v "$name" '%s' "$REPLY"
  unset REPLY
}
BOT_TOKEN="${BOT_TOKEN:-$(read_env_value BOT_TOKEN)}"
ADMIN_IDS="${ADMIN_IDS:-$(read_env_value ADMIN_IDS)}"
SUPPORT_USERNAME="${SUPPORT_USERNAME:-$(read_env_value SUPPORT_USERNAME)}"
WEB_ADMIN_PASSWORD="${WEB_ADMIN_PASSWORD:-$(read_env_value WEB_ADMIN_PASSWORD)}"
WEB_ADMIN_SECRET="${WEB_ADMIN_SECRET:-$(read_env_value WEB_ADMIN_SECRET)}"
WEB_ADMIN_PORT="${WEB_ADMIN_PORT:-$(read_env_value WEB_ADMIN_PORT)}"
DOMAIN="${DOMAIN:-vortexnett.shop}"
TLS_EMAIL="${TLS_EMAIL:-}"
if [[ -z "$BOT_TOKEN" ]]; then read_tty BOT_TOKEN "توکن تازه‌ی ربات: "; fi
[[ -n "$BOT_TOKEN" ]] || { echo "توکن خالی است." >&2; exit 1; }
if [[ -z "$ADMIN_IDS" ]]; then read_tty ADMIN_IDS "شناسه عددی ادمین‌ها (با کاما جدا): "; fi
[[ "$ADMIN_IDS" =~ ^[0-9]+(,[0-9]+)*$ ]] || { echo "ADMIN_IDS نامعتبر است." >&2; exit 1; }
SUPPORT_USERNAME="${SUPPORT_USERNAME:-}"
if [[ -z "$WEB_ADMIN_PASSWORD" ]]; then
  read_tty WEB_ADMIN_PASSWORD "رمز اختصاصی پنل وب (حداقل ۱۴ نویسه): " secret
fi
[[ ${#WEB_ADMIN_PASSWORD} -ge 14 ]] || { echo "رمز پنل باید حداقل ۱۴ نویسه باشد." >&2; exit 1; }
WEB_ADMIN_PORT="${WEB_ADMIN_PORT:-8080}"
[[ "$WEB_ADMIN_PORT" =~ ^[0-9]+$ ]] && (( WEB_ADMIN_PORT >= 1024 && WEB_ADMIN_PORT <= 65535 )) || { echo "پورت پنل نامعتبر است." >&2; exit 1; }
[[ "$DOMAIN" =~ ^[A-Za-z0-9.-]+$ ]] || { echo "دامنه نامعتبر است." >&2; exit 1; }
if [[ -z "$TLS_EMAIL" ]]; then read_tty TLS_EMAIL "ایمیل برای گواهی HTTPS (Let's Encrypt): "; fi
[[ "$TLS_EMAIL" == *@*.* ]] || { echo "ایمیل HTTPS نامعتبر است." >&2; exit 1; }

apt-get update
apt-get install -y "$PYTHON_BIN" python3-venv python3-pip ca-certificates openssl nginx certbot python3-certbot-nginx
WEB_ADMIN_SECRET="${WEB_ADMIN_SECRET:-$(openssl rand -hex 32)}"
if ! id "$SERVICE_USER" >/dev/null 2>&1; then useradd --system --home-dir "$INSTALL_DIR" --create-home --shell /usr/sbin/nologin "$SERVICE_USER"; fi
install -d -o "$SERVICE_USER" -g "$SERVICE_USER" "$INSTALL_DIR" "$INSTALL_DIR/data"

# Install code from this checkout, excluding local secrets and virtual environments.
tar -C "$SOURCE_DIR" --exclude='./.git' --exclude='./.env' --exclude='./.venv' --exclude='./venv' --exclude='./data' --exclude='*/__pycache__' --exclude='./__pycache__' -cf - . | tar -xf - -C "$INSTALL_DIR"
chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"
"$PYTHON_BIN" -m venv "$INSTALL_DIR/.venv"
"$INSTALL_DIR/.venv/bin/pip" install --upgrade pip
"$INSTALL_DIR/.venv/bin/pip" install -r "$INSTALL_DIR/requirements.txt"

umask 077
cat > "$INSTALL_DIR/.env" <<EOF
BOT_TOKEN=$BOT_TOKEN
ADMIN_IDS=$ADMIN_IDS
DATABASE_PATH=$INSTALL_DIR/data/coinvexi.sqlite3
PRICE_INTERVAL_SECONDS=240
PRICE_API_URL=https://api.coingecko.com/api/v3/simple/price
SUPPORT_USERNAME=$SUPPORT_USERNAME
WEB_ADMIN_PASSWORD=$WEB_ADMIN_PASSWORD
WEB_ADMIN_SECRET=$WEB_ADMIN_SECRET
WEB_ADMIN_PORT=$WEB_ADMIN_PORT
WEB_ADMIN_HOST=127.0.0.1
WEB_COOKIE_SECURE=1
EOF
chown "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR/.env"
chmod 600 "$INSTALL_DIR/.env"

cat > "/etc/systemd/system/${APP_NAME}.service" <<EOF
[Unit]
Description=COINVEXISHOP Telegram bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=$INSTALL_DIR/.env
ExecStart=$INSTALL_DIR/.venv/bin/python -m bot.main
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ReadWritePaths=$INSTALL_DIR/data

[Install]
WantedBy=multi-user.target
EOF
cat > "/etc/systemd/system/${APP_NAME}-web.service" <<EOF
[Unit]
Description=COINVEXI Owner Web Console
After=network-online.target ${APP_NAME}.service
Wants=network-online.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=$INSTALL_DIR/.env
ExecStart=$INSTALL_DIR/.venv/bin/python -m bot.web_admin
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ReadWritePaths=$INSTALL_DIR/data

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now "${APP_NAME}.service" "${APP_NAME}-web.service"
systemctl restart "${APP_NAME}.service" "${APP_NAME}-web.service"

# Configure the requested public domain and reverse proxy; the application port stays private.
install -d /etc/nginx/sites-available /etc/nginx/sites-enabled
cat > "/etc/nginx/sites-available/${DOMAIN}" <<EOF
server {
    listen 80;
    server_name ${DOMAIN};
    client_max_body_size 1m;
    location / {
        proxy_pass http://127.0.0.1:${WEB_ADMIN_PORT};
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 30s;
    }
}
EOF
ln -sfn "/etc/nginx/sites-available/${DOMAIN}" "/etc/nginx/sites-enabled/${DOMAIN}"
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl enable --now nginx
systemctl reload nginx

# Keep SSH reachable, expose HTTP/S to the ACME challenge and deny direct app-port access when UFW is active.
if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q 'Status: active'; then
  ufw allow OpenSSH >/dev/null || true
  ufw allow 'Nginx Full' >/dev/null
  ufw deny "${WEB_ADMIN_PORT}/tcp" >/dev/null || true
fi
# DNS for the domain must already resolve to this server before certificate issuance.
certbot --nginx --non-interactive --agree-tos --email "$TLS_EMAIL" --redirect -d "$DOMAIN"
echo
systemctl --no-pager --full status "${APP_NAME}.service" "${APP_NAME}-web.service" || true
echo "نصب کامل شد: https://${DOMAIN}"
echo "مشاهده لاگ ربات: journalctl -u ${APP_NAME} -f"
echo "مشاهده لاگ پنل: journalctl -u ${APP_NAME}-web -f"
