#!/bin/bash
# ============================================================
# Hermes Bot - Deployment Script untuk Ubuntu VPS
# Tailscale IP: 100.71.79.55
# ============================================================

set -e

echo "🚀 Deploying Hermes Bot to VPS..."

# Konfigurasi
DEPLOY_USER="ubuntu"
DEPLOY_DIR="/opt/hermes-bot"
SERVICE_NAME="hermes-bot"
REPO_URL="https://github.com/bokirbeling/hermes-preskal-bot.git"  # Ganti dengan repo Anda

# Warna untuk output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function untuk print dengan warna
print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check jika dijalankan sebagai root
if [ "$EUID" -ne 0 ]; then 
    print_error "Script ini harus dijalankan dengan sudo"
    exit 1
fi

print_info "Step 1/8: Update system packages..."
apt-get update -qq

print_info "Step 2/8: Install dependencies (Node.js 18+, git, build-essential)..."
if ! command -v node &> /dev/null; then
    curl -fsSL https://deb.nodesource.com/setup_18.x | bash -
    apt-get install -y nodejs
fi

apt-get install -y git build-essential

print_info "Node version: $(node --version)"
print_info "NPM version: $(npm --version)"

print_info "Step 3/8: Install PM2 globally..."
if ! command -v pm2 &> /dev/null; then
    npm install -g pm2
fi

print_info "Step 4/8: Create deploy directory..."
mkdir -p $DEPLOY_DIR
cd $DEPLOY_DIR

print_info "Step 5/8: Clone/Update repository..."
if [ -d ".git" ]; then
    print_info "Repository exists, pulling latest changes..."
    git fetch --all
    git reset --hard origin/main
    git pull origin main
else
    print_info "Cloning repository..."
    git clone $REPO_URL .
fi

print_info "Step 6/8: Install NPM dependencies..."
npm install --production

print_info "Step 7/8: Setup environment..."
if [ ! -f ".env" ]; then
    print_warn ".env file not found!"
    print_info "Copying .env.example to .env..."
    cp .env.example .env
    print_warn "❗ IMPORTANT: Edit .env and fill in your credentials!"
    print_warn "   nano $DEPLOY_DIR/.env"
    print_warn "   Required: SUPABASE_URL, SUPABASE_SERVICE_KEY, WA_ADMIN_NUMBER"
else
    print_info ".env file already exists"
fi

print_info "Step 8/8: Setup PM2 and start bot..."
# Stop existing process
pm2 delete $SERVICE_NAME 2>/dev/null || true

# Start bot
pm2 start src/bot.js --name $SERVICE_NAME
pm2 save

# Setup PM2 startup script
pm2 startup systemd -u $DEPLOY_USER --hp /home/$DEPLOY_USER

print_info "Setting correct permissions..."
chown -R $DEPLOY_USER:$DEPLOY_USER $DEPLOY_DIR

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
print_info "✅ Deployment complete!"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "📋 Next steps:"
echo "  1. Edit .env file: nano $DEPLOY_DIR/.env"
echo "  2. Restart bot: pm2 restart $SERVICE_NAME"
echo "  3. View logs: pm2 logs $SERVICE_NAME"
echo "  4. Check status: pm2 status"
echo ""
echo "🔍 Useful commands:"
echo "  pm2 logs $SERVICE_NAME          # View logs"
echo "  pm2 restart $SERVICE_NAME       # Restart bot"
echo "  pm2 stop $SERVICE_NAME          # Stop bot"
echo "  pm2 monit                       # Monitor resources"
echo ""
echo "📱 Scan QR code di logs untuk login WhatsApp!"
echo "   pm2 logs $SERVICE_NAME --lines 50"
echo ""
