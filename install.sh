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
if [[ ! -f "bot/main.py" || ! -f requirements.txt ]]; then
  if ! command -v git >/dev/null; then apt-get update; apt-get install -y git; fi
  TMP_SOURCE="$(mktemp -d)"
  trap 'rm -rf "$TMP_SOURCE"' EXIT
  git clone --depth 1 --branch "$SOURCE_REF" "$SOURCE_REPO" "$TMP_SOURCE/project"
  cd "$TMP_SOURCE/project"
fi
if [[ ! -f "bot/main.py" || ! -f requirements.txt ]]; then echo "دانلود پروژه کامل نشد؛ پوشه پروژه معتبر نیست." >&2; exit 1; fi

# Preserve existing credentials on upgrades: no token/admin re-entry after first install.
read_env_value() { sed -n "s/^$1=//p" "$INSTALL_DIR/.env" 2>/dev/null | head -n 1; }
BOT_TOKEN="${BOT_TOKEN:-$(read_env_value BOT_TOKEN)}"
ADMIN_IDS="${ADMIN_IDS:-$(read_env_value ADMIN_IDS)}"
SUPPORT_USERNAME="${SUPPORT_USERNAME:-$(read_env_value SUPPORT_USERNAME)}"
WEB_ADMIN_PASSWORD="${WEB_ADMIN_PASSWORD:-$(read_env_value WEB_ADMIN_PASSWORD)}"
WEB_ADMIN_SECRET="${WEB_ADMIN_SECRET:-$(read_env_value WEB_ADMIN_SECRET)}"
WEB_ADMIN_PORT="${WEB_ADMIN_PORT:-$(read_env_value WEB_ADMIN_PORT)}"
if [[ -z "$BOT_TOKEN" ]]; then read -rp "Telegram Bot Token: " BOT_TOKEN </dev/tty; fi
[[ -n "$BOT_TOKEN" ]] || { echo "توکن خالی است." >&2; exit 1; }
if [[ -z "$ADMIN_IDS" ]]; then read -rp "شناسه عددی ادمین‌ها (با کاما جدا): " ADMIN_IDS </dev/tty; fi
[[ "$ADMIN_IDS" =~ ^[0-9]+(,[0-9]+)*$ ]] || { echo "ADMIN_IDS نامعتبر است." >&2; exit 1; }
SUPPORT_USERNAME="${SUPPORT_USERNAME:-}"
if [[ -z "$WEB_ADMIN_PASSWORD" ]]; then
  read -rsp "رمز اختصاصی پنل وب (حداقل ۱۴ نویسه): " WEB_ADMIN_PASSWORD </dev/tty; echo
fi
[[ ${#WEB_ADMIN_PASSWORD} -ge 14 ]] || { echo "رمز پنل باید حداقل ۱۴ نویسه باشد." >&2; exit 1; }
WEB_ADMIN_SECRET="${WEB_ADMIN_SECRET:-$(openssl rand -hex 32)}"
WEB_ADMIN_PORT="${WEB_ADMIN_PORT:-8080}"
[[ "$WEB_ADMIN_PORT" =~ ^[0-9]+$ ]] && (( WEB_ADMIN_PORT >= 1024 && WEB_ADMIN_PORT <= 65535 )) || { echo "پورت پنل نامعتبر است." >&2; exit 1; }

apt-get update
apt-get install -y "$PYTHON_BIN" python3-venv python3-pip ca-certificates openssl
if ! id "$SERVICE_USER" >/dev/null 2>&1; then useradd --system --home-dir "$INSTALL_DIR" --create-home --shell /usr/sbin/nologin "$SERVICE_USER"; fi
install -d -o "$SERVICE_USER" -g "$SERVICE_USER" "$INSTALL_DIR" "$INSTALL_DIR/data"

# Install code from this checkout, excluding local secrets and virtual environments.
tar --exclude='./.git' --exclude='./.env' --exclude='./.venv' --exclude='./venv' --exclude='./data' --exclude='./__pycache__' -cf - . | tar -xf - -C "$INSTALL_DIR"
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
echo
systemctl --no-pager --full status "${APP_NAME}.service" || true
echo "نصب کامل شد. مشاهده لاگ: journalctl -u ${APP_NAME} -f"
