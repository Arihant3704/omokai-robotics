# Demo Videos — Recording Guide

This directory holds MP4 recordings of all four demonstration scenarios.

---

## Video Checklist

> Each video must show the **complete pipeline without cuts** between prompt entry and drone execution.

| Filename | Mode | Duration | Status |
|---|---|---|---|
| `core_demo.mp4` | Core patrol loop | 3–5 min | ⬜ Not recorded |
| `vision_demo.mp4` | Vision detection + follow | 3–5 min | ⬜ Not recorded |
| `slam_demo.mp4` | SLAM autonomous navigation | 3–5 min | ⬜ Not recorded |
| `multiagent_demo.mp4` | 3-drone wedge formation | 3–5 min | ⬜ Not recorded |

---

## Recording Setup

### Prerequisites
```bash
sudo apt install ffmpeg tmux
# OR install OBS Studio for higher quality
```

### Quick Record (automated script)
```bash
# Each command opens a 3-pane tmux session + starts ffmpeg screen grab
bash scripts/record_demo.sh core
bash scripts/record_demo.sh vision
bash scripts/record_demo.sh slam
bash scripts/record_demo.sh multi
```
- Detach tmux with **Ctrl+B → D** to stop recording.
- Output: `demo/{mode}_demo_{timestamp}.mp4`

### Or via Makefile shortcuts
```bash
make demo-core
make demo-vision
make demo-slam
make demo-multi
```

---

## Required Screen Content Per Video

### Video 1 — Core Demo (`core_demo.mp4`)
- [ ] Terminal pane: user types prompt
- [ ] LLM JSON response pretty-printed
- [ ] `✅ Mission validated` message
- [ ] Gazebo: drone arms → takeoff → waypoints → land
- [ ] Telemetry log visible in second pane

### Video 2 — Vision Demo (`vision_demo.mp4`)
- [ ] Prompt: *"Find and follow the person below"*
- [ ] Gazebo: walking actor model visible
- [ ] Detection alert: `⚠️ Target 'person' detected — snapshot saved`
- [ ] Drone yaws and tracks the target
- [ ] Bounding-box snapshot visible in `./detections/`

### Video 3 — SLAM Demo (`slam_demo.mp4`)
- [ ] RViz2: live map being built
- [ ] Prompt: *"Navigate autonomously to the far end of the room"*
- [ ] Nav2 path shown in RViz2
- [ ] Robot avoids dynamically placed obstacle
- [ ] Completed map shown at end

### Video 4 — Multi-Agent Demo (`multiagent_demo.mp4`)
- [ ] Three drones visible in Gazebo on coloured pads
- [ ] Prompt: *"All three sweep in wedge formation"*
- [ ] Per-agent JSON array with GPS offsets printed
- [ ] Formation maintained during flight (top-down view)
- [ ] All three land on completion

---

## Full-Screen Layout Recommendation

```
┌──────────────────────┬──────────────────────┐
│  CLI + LLM output    │  Tail mission log     │
│  (left pane)         │  (right pane)         │
├──────────────────────┴──────────────────────┤
│  Gazebo / RViz2 window (bottom, maximised)  │
└─────────────────────────────────────────────┘
```

The record_demo.sh script sets this layout automatically using tmux.
