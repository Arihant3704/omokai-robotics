#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
# Omokai Robotics — Quick Setup Script
# Run once on a clean Ubuntu 22.04 machine (or inside Docker)
# ─────────────────────────────────────────────────────────────────────────────

set -e

echo "═══════════════════════════════════════════════"
echo "  Omokai Robotics — Environment Setup"
echo "═══════════════════════════════════════════════"

# ── System dependencies ───────────────────────────────────────────────────────
echo "[1/5] Installing system dependencies..."
sudo apt-get update -qq
sudo apt-get install -y --no-install-recommends \
    python3-pip \
    python3-venv \
    ffmpeg \
    tmux \
    x11-utils \
    curl \
    git \
    docker-compose-plugin

# ── Python virtual environment ────────────────────────────────────────────────
echo "[2/5] Creating Python venv..."
python3 -m venv .venv
source .venv/bin/activate

echo "[3/5] Installing Python dependencies..."
pip install --upgrade pip -q
pip install -r requirements.txt -q
pip install --no-deps mavsdk==3.15.3 -q

# ── Download YOLOv8 nano weights ──────────────────────────────────────────────
echo "[4/5] Downloading YOLOv8n weights..."
mkdir -p detector/models
if [ ! -f detector/models/yolov8n.pt ]; then
    python3 -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"
    cp ~/.config/Ultralytics/yolov8n.pt detector/models/ 2>/dev/null || \
    find ~/.cache -name "yolov8n.pt" -exec cp {} detector/models/ \; 2>/dev/null || \
    echo "  Weights will be auto-downloaded on first run"
else
    echo "  YOLOv8n weights already present"
fi

# ── .env file ─────────────────────────────────────────────────────────────────
echo "[5/5] Setting up .env..."
if [ ! -f .env ]; then
    cat > .env << 'EOF'
# Copy this file and fill in your API key(s)
GEMINI_API_KEY=your_gemini_api_key_here
OPENAI_API_KEY=
LLM_PROVIDER=gemini
TRACK_TARGET=person
CONFIDENCE_THRESHOLD=0.5
EOF
    echo "  Created .env — please fill in your GEMINI_API_KEY"
else
    echo "  .env already exists"
fi

echo ""
echo "═══════════════════════════════════════════════"
echo "  ✅ Setup complete!"
echo ""
echo "  Next steps:"
echo "  1. Edit .env and add your GEMINI_API_KEY"
echo "  2. source .venv/bin/activate"
echo "  3. docker compose up -d px4-sitl-1"
echo "  4. python mission_control/cli.py --dry-run \"Patrol the perimeter loop twice at 15 m\""
echo "═══════════════════════════════════════════════"
