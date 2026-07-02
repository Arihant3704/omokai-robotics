#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
# Omokai Robotics — Automated Demo Video Recording Script
# ─────────────────────────────────────────────────────────────────────────────

set -e

MODE=${1:-core}
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
OUTPUT="./demo/${MODE}_demo.mp4"
SESSION="omokai_demo_${MODE}"

# Map modes to CLI commands
if [ "$MODE" = "core" ]; then
  CLI_COMMAND=".venv/bin/python mission_control/cli.py --provider mock \"Patrol the perimeter loop twice at 15 metres\""
elif [ "$MODE" = "vision" ]; then
  CLI_COMMAND=".venv/bin/python mission_control/cli.py --provider mock \"Find and follow the person below\""
elif [ "$MODE" = "slam" ]; then
  CLI_COMMAND=".venv/bin/python mission_control/cli.py --provider mock \"Navigate autonomously to the far end of the room\""
elif [ "$MODE" = "multi" ]; then
  CLI_COMMAND=".venv/bin/python mission_control/cli.py --multi --provider mock \"All three drones sweep in wedge formation\""
else
  echo "Unknown mode: $MODE"
  exit 1
fi

echo "═══════════════════════════════════════════════"
echo "  Omokai Automated Recorder — Mode: ${MODE^^}"
echo "  Output: $OUTPUT"
echo "  Command: $CLI_COMMAND"
echo "═══════════════════════════════════════════════"

mkdir -p ./demo

export DISPLAY=:1
export XAUTHORITY=/run/user/1000/gdm/Xauthority

# Kill any existing session and terminal
tmux kill-session -t "$SESSION" 2>/dev/null || true
pkill -f "xterm.*$SESSION" || true

# Create 3-pane tmux layout
tmux new-session -d -s "$SESSION" -x 220 -y 50

# Pane 0 (top-left): Mission control CLI
tmux send-keys -t "$SESSION:0.0" "cd $(pwd) && export \$(grep -v '^#' .env | xargs)" Enter
tmux send-keys -t "$SESSION:0.0" "clear" Enter

# Pane 1 (top-right): Log tail
tmux split-window -h -t "$SESSION:0"
tmux send-keys -t "$SESSION:0.1" "tail -f ./logs/*.jsonl 2>/dev/null || echo 'Waiting for logs...'" Enter

# Pane 2 (bottom): Status
tmux split-window -v -t "$SESSION:0.0"
tmux send-keys -t "$SESSION:0.2" "watch -n1 'docker compose ps 2>/dev/null | head -20'" Enter

tmux select-layout -t "$SESSION" main-vertical

# Launch xterm attached to tmux on display :1
xterm -fullscreen -display :1 -e "tmux attach -t $SESSION" &
XTERM_PID=$!

echo "⏳ Waiting for xterm to initialize..."
sleep 3

# Start ffmpeg screen recording
echo "🎬 Starting screen recording via ffmpeg..."
ffmpeg -y \
  -f x11grab \
  -video_size 1920x1080 \
  -framerate 30 \
  -i :1 \
  -c:v libx264 \
  -preset ultrafast \
  -crf 23 \
  -pix_fmt yuv420p \
  "$OUTPUT" &
FFMPEG_PID=$!

sleep 2

# Send the CLI command to start execution
echo "🚀 Sending CLI command..."
tmux send-keys -t "$SESSION:0.0" "$CLI_COMMAND" Enter

# Wait for CLI command to finish
echo "⏳ Monitoring execution..."
sleep 5 # Give it time to start

while pgrep -f "mission_control/cli.py" > /dev/null; do
  sleep 2
done

echo "🏁 CLI finished. Letting it settle..."
sleep 5

# Stop recording and clean up
echo "🛑 Stopping recording and cleaning up..."
kill $FFMPEG_PID 2>/dev/null || true
wait $FFMPEG_PID 2>/dev/null || true
kill $XTERM_PID 2>/dev/null || true
pkill -f "xterm.*$SESSION" || true
tmux kill-session -t "$SESSION" 2>/dev/null || true

echo "✅ Video saved to: $OUTPUT"
echo "   File size: $(du -sh "$OUTPUT" 2>/dev/null | cut -f1)"
