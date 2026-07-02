# Omokai Robotics — NL-Controlled Drone System

> **Take-home task submission** for Omokai Robotics Engineering role.
> Demonstrates a complete prompt → LLM → validated JSON → deterministic executor → PX4 SITL pipeline.

---

## Quick Start (3 commands)

```bash
# 1. Clone and setup
git clone <your-repo-url> omokai-robotics
cd omokai-robotics
cp .env.example .env && nano .env   # add GEMINI_API_KEY

# 2. Start PX4 SITL
docker compose up -d px4-sitl-1

# 3. Run a mission (dry run — no flight)
python mission_control/cli.py --dry-run "Patrol the perimeter loop twice at 15 metres"
```

To actually fly:
```bash
python mission_control/cli.py "Patrol the perimeter loop twice at 15 metres"
```

---

## Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| OS | Ubuntu 22.04 | Other Linux may work |
| Docker + Compose | 29.x | `docker compose` (v2 plugin) |
| Python | 3.10 | |
| Gemini API key | — | Free tier is sufficient for dev |

```bash
bash scripts/setup.sh    # installs deps, venv, downloads YOLOv8n weights
```

---

## Pipeline Architecture

```
Operator Prompt
      │
      ▼
 LLM Planner        ← gemini-flash / gpt-4o-mini / ollama
      │  (proposes JSON, never flies)
      ▼
 Pydantic Validator  ← schema + hard safety rules (altitude, speed, geofence)
      │  (rejects bad plans; retries LLM up to 3×)
      ▼
 Deterministic Executor  ← MAVSDK-Python (same JSON = same flight, always)
      │
      ▼
 PX4 SITL + Gazebo Harmonic
```

**Key design principle:** The LLM is **never** in the MAVLink control loop.

---

## Modes

### Core Task — Single Drone Patrol

```bash
python mission_control/cli.py "Fly the inspection route and return to start"
python mission_control/cli.py "Patrol the perimeter loop twice at 20 metres, speed 8 m/s"
```

### Challenge 3 — Vision AI Target Detection + Follow

```bash
docker compose --profile vision up -d
python mission_control/cli.py "Find and follow the person below"
# → Snapshots saved to ./detections/
# → Drone auto-follows detected target
```

### Challenge 2 — Autonomous Navigation (Ground Robot)

```bash
# Requires ROS 2 Humble + Nav2 + SLAM Toolbox (see ARCHITECTURE.md)
python mission_control/cli.py "Navigate autonomously to the far end of the room"
```

### Challenge 1 — Multi-Agent Formation

```bash
docker compose --profile multi up -d    # starts 3 PX4 SITL instances
python mission_control/cli.py --multi "All three drones sweep the area in a wedge formation"
# Or with standalone compose:
docker compose -f docker-compose.multi.yml up -d
```

---

## Web UI

A dark-mode Flask dashboard — same pipeline as the CLI, accessible in the browser.

```bash
pip install flask
python mission_control/web_ui.py    # → http://localhost:5000
# Or:
make web
```

Features: NL prompt input, provider selector, dry-run checkbox, mission history table, raw JSON viewer.

---

## CLI Reference

```
python mission_control/cli.py [OPTIONS] PROMPT

Options:
  --provider {gemini,openai,ollama}   LLM backend (default: gemini)
  --dry-run                           Plan + validate only, no flight
  --multi                             Multi-agent mode (one thread per agent)
```

Environment variables:
```bash
GEMINI_API_KEY=...     # Required for Gemini provider
LLM_PROVIDER=gemini    # gemini | openai | ollama
TRACK_TARGET=person    # COCO class for vision tracking
```

---

## Makefile Shortcuts

```bash
make help          # list all targets
make test          # run 29 tests
make dry-run       # dry-run patrol with mock LLM
make dry-vision    # dry-run vision mission
make dry-multi     # dry-run 3-drone wedge
make web           # start Flask web UI
make sim           # start single-drone Docker SITL
make sim-multi     # start 3-drone Docker SITL
make manual-test   # arm → square → land (MAVSDK)
make clean         # wipe logs and caches
```

---

## Running Tests

```bash
source .venv/bin/activate
pytest -v          # runs all 29 tests from project root
```

Expected: **29 tests pass** (15 validator tests + 14 formation manager tests).

---

## Docker Compose Reference

```bash
docker compose up -d px4-sitl-1                    # Core task
docker compose --profile multi up -d               # 3 drones
docker compose --profile vision up -d              # + YOLO detector/follower
docker compose logs -f mission-control             # Live logs
docker compose down                                # Teardown
```

---

## Demo Videos

| Video | Mode | Location |
|---|---|---|
| `core_demo.mp4` | Core patrol loop | `demo/` |
| `vision_demo.mp4` | Vision detection + follow | `demo/` |
| `slam_demo.mp4` | SLAM autonomous navigation | `demo/` |
| `multiagent_demo.mp4` | 3-drone wedge formation | `demo/` |

Record a new video:
```bash
bash scripts/record_demo.sh core     # or vision, slam, multi
```

---

## Repository Structure

```
omokai-robotics/
├── mission_control/
│   ├── planner.py       # LLM → candidate JSON
│   ├── validator.py     # Pydantic + safety rules
│   ├── executor.py      # MAVSDK deterministic runner
│   ├── cli.py           # Main entry point
│   └── schemas/mission_v1.py
├── detector/
│   ├── detector_node.py # YOLOv8 ROS 2 node
│   └── follower_node.py # PID target follower
├── formation/
│   └── formation_manager.py  # Multi-agent geometry
├── worlds/inspection_world.sdf
├── docker-compose.yml
├── docker-compose.multi.yml  # Standalone 3-drone compose
├── pytest.ini                # Test config (excludes ROS plugins)
├── scripts/
│   ├── setup.sh
│   └── record_demo.sh
└── demo/               # Video recordings
```

---

## Sources

See [SOURCES.md](SOURCES.md) for full citation list with licenses.
See [ARCHITECTURE.md](ARCHITECTURE.md) for technical deep-dive.
