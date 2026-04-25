#!/bin/bash
# Deploy hermes-petpi to a Raspberry Pi over SSH.
#
# Usage: ./sync.sh pi@raspberrypi.local
#        ./sync.sh pi@192.168.1.100
#
# This script:
#  1. rsyncs the project directory (excluding venv, .git, __pycache__)
#  2. Installs Python dependencies via pip
#  3. Enables and starts the systemd service

set -e

if [ $# -ne 1 ]; then
    echo "Usage: $0 pi@hostname-or-ip"
    echo "Example: $0 pi@pizero.local"
    exit 1
fi

TARGET="$1"

# Derive paths from script location
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_NAME="hermes-petpi"

echo "=== Deploying $PROJECT_NAME to $TARGET ==="
echo ""
echo "1. Syncing files..."
rsync -av --progress \
    --exclude='.git/' \
    --exclude='.venv/' \
    --exclude='venv/' \
    --exclude='__pycache__/' \
    --exclude='*.pyc' \
    --exclude='.env' \
    "$SCRIPT_DIR/" "$TARGET:/home/pi/$PROJECT_NAME/"

echo ""
echo "2. Installing Python dependencies on target..."
ssh "$TARGET" "cd /home/pi/$PROJECT_NAME && python3 -m pip install --user --upgrade pip"
ssh "$TARGET" "cd /home/pi/$PROJECT_NAME && python3 -m pip install --user -r requirements.txt"

echo ""
echo "3. Copying systemd service..."
ssh "$TARGET" "sudo cp /home/pi/$PROJECT_NAME/hermes-petpi.service /etc/systemd/system/hermes-petpi.service"
ssh "$TARGET" "sudo systemctl daemon-reload"
ssh "$TARGET" "sudo systemctl enable hermes-petpi"

echo ""
echo "4. Restarting service..."
ssh "$TARGET" "sudo systemctl restart hermes-petpi"
sleep 2
ssh "$TARGET" "sudo systemctl status hermes-petpi --no-pager -l"

echo ""
echo "✅ Deploy complete!"
echo ""
echo "View logs on Pi:"
echo "  ssh $TARGET 'sudo journalctl -u hermes-petpi -f'"
echo ""
echo "Check service status:"
echo "  ssh $TARGET 'sudo systemctl status hermes-petpi'"
echo ""
echo "Don't forget to configure your .env on the Pi:"
echo "  ssh $TARGET 'nano /home/pi/hermes-petpi/.env'"
