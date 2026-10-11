#!/bin/bash
# ============================================================
# Deploy Hermes Bot ke Tencent Server (100.71.79.55)
# ============================================================

# Server info
SERVER_IP="100.71.79.55"
SERVER_USER="ubuntu"
SSH_KEY="C:/Users/hanzc/.ssh/id_rsa_natanetwork"
DEPLOY_DIR="/opt/hermes-bot"

echo "🚀 Deploying Hermes to Tencent Server..."

# 1. Copy files via SCP
echo "📦 Step 1: Copying files..."
scp -i "$SSH_KEY" -r \
  .env.example \
  .gitignore \
  package.json \
  README.md \
  README-HERMES.md \
  PRESKAL_INFO.md \
  SETUP-COMPLETE.md \
  DEPLOY-VPS.md \
  deploy-to-vps.sh \
  src/ \
  ${SERVER_USER}@${SERVER_IP}:/tmp/hermes-bot/

# 2. SSH dan setup
echo "🔧 Step 2: Installing on server..."
ssh -i "$SSH_KEY" ${SERVER_USER}@${SERVER_IP} << 'ENDSSH'
  set -e
  
  echo "Creating deploy directory..."
  sudo mkdir -p /opt/hermes-bot
  sudo chown ubuntu:ubuntu /opt/hermes-bot
  
  echo "Moving files..."
  cp -r /tmp/hermes-bot/* /opt/hermes-bot/
  cd /opt/hermes-bot
  
  echo "Installing dependencies..."
  npm install --production
  
  echo "Setup .env..."
  if [ ! -f .env ]; then
    cp .env.example .env
    echo "⚠️  Edit .env file: nano /opt/hermes-bot/.env"
  fi
  
  echo "Starting with PM2..."
  pm2 delete hermes-bot 2>/dev/null || true
  pm2 start src/bot.js --name hermes-bot
  pm2 save
  
  echo "✅ Deployment complete!"
  echo ""
  echo "Next steps:"
  echo "1. nano /opt/hermes-bot/.env (fill credentials)"
  echo "2. pm2 restart hermes-bot"
  echo "3. pm2 logs hermes-bot (scan QR code)"
ENDSSH

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ Deployment complete!"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "SSH ke server untuk lanjutkan:"
echo "  ssh -i ~/.ssh/id_rsa_natanetwork ubuntu@100.71.79.55"
echo ""
echo "Edit .env:"
echo "  nano /opt/hermes-bot/.env"
echo ""
echo "Restart bot:"
echo "  pm2 restart hermes-bot"
echo ""
echo "View logs & scan QR:"
echo "  pm2 logs hermes-bot"
