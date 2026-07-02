#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
# Omokai Robotics — Demo Video Recording Script
# Records a tmux session split into 3 panes (CLI + logs + Gazebo)
# Usage:
#   chmod +x scripts/record_demo.sh
#   ./scripts/record_demo.sh core
#   ./scripts/record_demo.sh vision
#   ./scripts/record_demo.sh slam
#   ./scripts/record_demo.sh multi
# ─────────────────────────────────────────────────────────────────────────────

set -e

MODE=${1:-core}
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
OUTPUT="./demo/${MODE}_demo_${TIMESTAMP}.mp4"
SESSION="omokai_demo_${MODE}"

echo "═══════════════════════════════════════════════"
echo "  Omokai Demo Recorder — Mode: ${MODE^^}"
echo "  Output: $OUTPUT"
echo "═══════════════════════════════════════════════"

mkdir -p ./demo

# Kill any existing session
tmux kill-session -t "$SESSION" 2>/dev/null || true

# Create 3-pane tmux layout
tmux new-session -d -s "$SESSION" -x 220 -y 50

# Pane 0 (top-left): Mission control CLI
tmux send-keys -t "$SESSION:0.0" "cd $(pwd) && source .env 2>/dev/null; echo 'Ready for prompt...'" Enter

# Pane 1 (top-right): Log tail
tmux split-window -h -t "$SESSION:0"
tmux send-keys -t "$SESSION:0.1" "tail -f ./logs/*.jsonl 2>/dev/null || echo 'Waiting for logs...'" Enter

# Pane 2 (bottom): Status
tmux split-window -v -t "$SESSION:0.0"
tmux send-keys -t "$SESSION:0.2" "watch -n1 'docker compose ps 2>/dev/null | head -20'" Enter

tmux select-layout -t "$SESSION" main-vertical

echo ""
echo "🎬 Starting screen recording via ffmpeg..."
echo "   Press Ctrl+C to stop recording"
echo ""

# Get screen resolution
RESOLUTION=$(xdpyinfo 2>/dev/null | grep dimensions | awk '{print $2}' || echo "1920x1080")

# Start recording
ffmpeg -y \
  -f x11grab \
  -video_size "$RESOLUTION" \
  -framerate 30 \
  -i "${DISPLAY:-:0}" \
  -c:v libx264 \
  -preset ultrafast \
  -crf 23 \
  -pix_fmt yuv420p \
  "$OUTPUT" &

FFMPEG_PID=$!

# Attach tmux session (blocks until user detaches with Ctrl+B D)
echo "Attaching to tmux session '$SESSION'..."
echo "  → Detach with: Ctrl+B then D  (this stops recording)"
echo ""
tmux attach -t "$SESSION"

# Stop recording after detach
echo ""
echo "🛑 Stopping recording..."
kill $FFMPEG_PID 2>/dev/null || true
wait $FFMPEG_PID 2>/dev/null || true

echo "✅ Video saved to: $OUTPUT"
echo "   File size: $(du -sh "$OUTPUT" 2>/dev/null | cut -f1)"
