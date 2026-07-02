# ─────────────────────────────────────────────────────────────────────────────
# Omokai Robotics — Makefile
# One-liner shortcuts for every workflow.
# Usage: make <target>
# ─────────────────────────────────────────────────────────────────────────────

.PHONY: help setup test lint dry-run web \
        sim sim-multi sim-vision sim-down \
        demo-core demo-vision demo-slam demo-multi \
        logs clean

VENV     := .venv/bin/python
PIP      := .venv/bin/pip
PYTEST   := .venv/bin/python -m pytest
CLI      := $(VENV) mission_control/cli.py
WEB      := $(VENV) mission_control/web_ui.py
PROVIDER ?= mock

help:   ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
	  | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ── Setup ────────────────────────────────────────────────────────────────────

setup:  ## Install Python deps into .venv
	bash scripts/setup.sh

install-flask:  ## Add Flask for the web UI
	$(PIP) install flask

# ── Tests ────────────────────────────────────────────────────────────────────

test:   ## Run all 29 tests
	$(PYTEST) -v

test-watch: ## Re-run tests on file changes (requires pytest-watch)
	$(VENV) -m ptw -- -v

lint:   ## Run basic style checks
	$(VENV) -m pyflakes mission_control/ formation/ detector/ || true

# ── CLI dry-runs (no flight, no Docker needed) ───────────────────────────────

dry-run:  ## Dry-run a patrol mission (mock LLM)
	$(CLI) --dry-run --provider $(PROVIDER) "Patrol the perimeter loop twice at 15 metres"

dry-vision:  ## Dry-run a vision/follow mission (mock LLM)
	$(CLI) --dry-run --provider $(PROVIDER) "Find and follow the person below"

dry-slam:  ## Dry-run a SLAM navigation mission (mock LLM)
	$(CLI) --dry-run --provider $(PROVIDER) "Navigate autonomously to the far end of the room"

dry-multi:  ## Dry-run a multi-agent wedge mission (mock LLM)
	$(CLI) --dry-run --multi --provider $(PROVIDER) "All three drones sweep in wedge formation"

# ── Web UI ───────────────────────────────────────────────────────────────────

web:  ## Start the Flask web UI at http://localhost:5000
	$(WEB)

# ── Simulation (requires Docker) ─────────────────────────────────────────────

sim:  ## Start single-drone PX4 SITL
	docker compose up -d px4-sitl-1
	@echo "PX4 SITL running. Connect MAVSDK at udpout://127.0.0.1:14580"

sim-multi:  ## Start 3-drone PX4 SITL stack
	docker compose -f docker-compose.multi.yml up -d
	@echo "3× PX4 SITL running on ports 14580/14581/14582"

sim-vision:  ## Start PX4 SITL + YOLO detector + follower
	docker compose --profile vision up -d
	@echo "Vision pipeline running. Check ./detections/ for snapshots."

sim-down:  ## Stop all simulation containers
	docker compose down
	docker compose -f docker-compose.multi.yml down 2>/dev/null || true

# ── Live flight (requires sim running) ───────────────────────────────────────

fly-core:  ## Run patrol mission via Gemini
	$(CLI) --provider gemini "Patrol the perimeter loop twice at 15 metres"

fly-vision:  ## Run vision/follow mission
	$(CLI) --provider gemini "Find and follow the person below"

fly-multi:  ## Run 3-drone wedge formation
	$(CLI) --multi --provider gemini "All three drones sweep in wedge formation"

manual-test:  ## Arm → takeoff → square → land (MAVSDK test)
	$(VENV) scripts/manual_test.py

# ── Recording ────────────────────────────────────────────────────────────────

demo-core:  ## Record core demo video
	bash scripts/automated_record.sh core

demo-vision:  ## Record vision demo video
	bash scripts/automated_record.sh vision

demo-slam:  ## Record SLAM demo video
	bash scripts/automated_record.sh slam

demo-multi:  ## Record multi-agent demo video
	bash scripts/automated_record.sh multi

# ── Utilities ────────────────────────────────────────────────────────────────

logs:  ## Tail all mission logs
	tail -f logs/*.jsonl 2>/dev/null || echo "No logs yet."

clean:  ## Remove logs, detections, pycache
	rm -rf logs/*.jsonl detections/*.jpg
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	@echo "Cleaned logs and caches."
