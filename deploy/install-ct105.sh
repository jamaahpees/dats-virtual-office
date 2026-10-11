#!/usr/bin/env bash
# Install or update DATS Command Center on CT105 from a staged release directory.
# Usage: install-ct105.sh /tmp/dats-release-<id>
set -euo pipefail

STAGE="${1:?staged release directory required}"
APP="/opt/dats-command-center"
UNIT="/etc/systemd/system/dats-command-center.service"

test -f "$STAGE/package.json" || { echo "staged release missing package.json"; exit 1; }
test -f "$STAGE/scripts/dev-server.cjs" || { echo "staged release missing dev-server"; exit 1; }

if systemctl is-active --quiet dats-command-center; then
  systemctl stop dats-command-center
fi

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
echo "files_installed=yes"
