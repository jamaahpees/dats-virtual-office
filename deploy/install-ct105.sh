#!/usr/bin/env bash
# Install or update DATS Command Center on CT105 for its local Cloudflare Tunnel.
# Usage: install-ct105.sh /tmp/dats-release-<id>
set -euo pipefail

STAGE="${1:?staged release directory required}"
APP="/opt/dats-command-center"
UNIT="/etc/systemd/system/dats-command-center.service"
BACKUP_ROOT="/opt/dats-command-center-backups/$(date -u +%Y%m%dT%H%M%SZ)-$$"
BACKUP_READY="no"

test -f "$STAGE/package.json" || { echo "staged release missing package.json"; exit 1; }
test -f "$STAGE/scripts/dev-server.cjs" || { echo "staged release missing dev-server"; exit 1; }
test -f "$APP/.env.local" || { echo "Commander environment missing; refusing deployment"; exit 1; }
test "$(stat -c '%a' "$APP/.env.local")" = "600" || { echo "Commander environment permissions must be 600"; exit 1; }
PUBLIC_ORIGIN="https://dats.hanzserver.web.id"

rollback() {
  status=$?
  trap - ERR
  set +e
  if [ "$BACKUP_READY" = "yes" ]; then
    systemctl stop dats-command-center >/dev/null 2>&1
    if [ -d "$APP" ]; then mv "$APP" "$BACKUP_ROOT/failed-app"; fi
    cp -a "$BACKUP_ROOT/app" "$APP"
    if [ -f "$BACKUP_ROOT/unit" ]; then
      cp -a "$BACKUP_ROOT/unit" "$UNIT"
    fi
    python3 "$STAGE/scripts/ct105_private_env.py" "$APP/.env.local" "$PUBLIC_ORIGIN" >/dev/null
    systemctl daemon-reload
    systemctl restart dats-command-center
    echo "Deployment failed; previous app restored with loopback tunnel binding. Backup: $BACKUP_ROOT"
  fi
  exit "$status"
}
trap rollback ERR

install -d -m 0700 "$BACKUP_ROOT"
cp -a "$APP" "$BACKUP_ROOT/app"
if [ -f "$UNIT" ]; then cp -a "$UNIT" "$BACKUP_ROOT/unit"; fi
BACKUP_READY="yes"

systemctl stop dats-command-center

mkdir -p "$APP" "$APP/logs"

if command -v rsync >/dev/null 2>&1; then
  rsync -a --delete \
    --exclude '.git' --exclude 'node_modules' --exclude 'logs' \
    --exclude '.env' --exclude '.env.local' --exclude '*.log' \
    "$STAGE/" "$APP/"
else
  find "$APP" -mindepth 1 -maxdepth 1 -exec rm -rf {} +
  tar -C "$STAGE" --exclude='./.git' --exclude='./node_modules' --exclude='./logs' \
      --exclude='./.env' --exclude='./.env.local' -cf - . | tar -C "$APP" -xf -
fi

cd "$APP"
if [ -f package-lock.json ]; then
  npm ci --omit=dev --no-audit --no-fund
else
  npm install --omit=dev --no-audit --no-fund
fi

install -m 0644 "$APP/deploy/dats-command-center.service" "$UNIT"
systemctl daemon-reload
systemctl enable dats-command-center >/dev/null 2>&1 || true
python3 "$APP/scripts/ct105_private_env.py" "$APP/.env.local" "$PUBLIC_ORIGIN"
systemctl restart dats-command-center

for attempt in $(seq 1 30); do
  listeners="$(ss -ltnH "sport = :12801")"
  if systemctl is-active --quiet dats-command-center && \
     [ "$(printf '%s\n' "$listeners" | sed '/^$/d' | wc -l)" -eq 1 ] && \
     printf '%s\n' "$listeners" | grep -Fq "127.0.0.1:12801"; then
    break
  fi
  sleep 1
done
systemctl is-active --quiet dats-command-center
listeners="$(ss -ltnH "sport = :12801")"
[ "$(printf '%s\n' "$listeners" | sed '/^$/d' | wc -l)" -eq 1 ]
printf '%s\n' "$listeners" | grep -Fq "127.0.0.1:12801"
session="$(curl --fail --silent --show-error --max-time 5 \
  -H 'Host: dats.hanzserver.web.id' \
  -H 'CF-Ray: installer-check' \
  -H 'CF-Connecting-IP: 203.0.113.8' \
  -H 'X-Forwarded-Proto: https' \
  "http://127.0.0.1:12801/api/auth/session")"
printf '%s' "$session" | grep -q '"enabled":true'
printf '%s' "$session" | grep -q '"totpEnabled":false'
login_page="$(curl --fail --silent --show-error --max-time 5 \
  -H 'Host: dats.hanzserver.web.id' \
  -H 'CF-Ray: installer-check' \
  -H 'CF-Connecting-IP: 203.0.113.8' \
  -H 'X-Forwarded-Proto: https' \
  "http://127.0.0.1:12801/")"
printf '%s' "$login_page" | grep -q 'Akses terbatas untuk Commander'
if printf '%s' "$login_page" | grep -q 'name="totp"'; then
  echo "TOTP harus nonaktif pada login awal"
  exit 1
fi

trap - ERR
echo "deployment=verified"
echo "bind=127.0.0.1:12801"
echo "public_origin=$PUBLIC_ORIGIN"
echo "backup=$BACKUP_ROOT"
