"""
Omokai CLI — Main Entry Point
Usage:
    python cli.py "Patrol the perimeter loop twice at 15 metres"
    python cli.py --provider openai "Find and follow the person below"
    python cli.py --multi "All three drones sweep the area in a wedge formation"
    python cli.py --dry-run "Inspect the north sector at 20 metres"
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import os

# ── logging setup ────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── path fix for direct invocation ───────────────────────────────────────────
sys.path.insert(0, os.path.dirname(__file__))
# Also add the project root so we can import formation and detector modules
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, project_root)

from planner import generate_mission_json
from validator import validate_mission
from executor import execute_mission
from formation.formation_manager import compute_formation_waypoints

address_mode = os.environ.get("PX4_ADDRESS_MODE", "udpout")
if address_mode == "udp":
    MAVSDK_PORT_MAP = {
        "drone_1": 14540,
        "drone_2": 14541,
        "drone_3": 14542,
        "turtlebot_1": None,   # uses Nav2, not MAVSDK
    }
else:
    MAVSDK_PORT_MAP = {
        "drone_1": 14580,
        "drone_2": 14581,
        "drone_3": 14582,
        "turtlebot_1": None,   # uses Nav2, not MAVSDK
    }


BANNER = """
╔══════════════════════════════════════════════════════╗
║       OMOKAI ROBOTICS — Mission Control CLI          ║
║  Prompt → LLM → Validated JSON → Executor → Sim     ║
╚══════════════════════════════════════════════════════╝
"""


def run_pipeline(prompt: str, provider: str, dry_run: bool, multi: bool):
    print(BANNER)

    # ── Step 1: LLM Planning ──────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"  STEP 1 — LLM PLANNER ({provider.upper()})")
    print(f"{'='*60}")
    print(f"  Prompt: \"{prompt}\"\n")

    try:
        raw_json = generate_mission_json(prompt, provider=provider, max_retries=3)
    except Exception as e:
        logger.error(f"[Planner] Failed: {e}")
        sys.exit(1)

    print("  ── Raw LLM Output ──")
    print(json.dumps(raw_json, indent=2))

    # ── Step 2: Validation ────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print("  STEP 2 — VALIDATOR")
    print(f"{'='*60}")

    result = validate_mission(raw_json)

    if not result.ok:
        print(f"\n  ❌ VALIDATION FAILED:")
        for err in result.errors:
            print(f"     • {err}")
        sys.exit(1)

    mission = result.mission
    print(f"\n  ✅ Mission validated: {mission.mission_id}")
    print(f"     Vehicle    : {mission.vehicle_id}")
    print(f"     Description: {mission.description}")
    print(f"     Waypoints  : {len(mission.waypoints)} × {mission.repeat} repeat(s)")
    print(f"     Altitude   : {mission.default_altitude_m} m")
    print(f"     Speed      : {mission.default_speed_mps} m/s")
    if mission.track_target:
        print(f"     Track      : {mission.track_target} (follow={mission.follow_on_detect})")
    if mission.agents and mission.formation:
        print(f"     Formation  : {mission.formation.value} — {len(mission.agents)} agents")
        try:
            agent_wps = compute_formation_waypoints(mission)
            for aw in agent_wps:
                print(f"       🚁 Agent {aw.vehicle_id}:")
                for idx, wp in enumerate(aw.waypoints):
                    print(f"         {idx+1}. lat={wp.lat:.7f}, lon={wp.lon:.7f}, alt={wp.alt_m}m")
        except Exception as e:
            print(f"       ⚠️ Error computing formation waypoints: {e}")
    elif mission.agents:
        print(f"     Agents     : {len(mission.agents)} (no formation preset)")

    # Save validated JSON
    import json as _json
    mission_path = f"./logs/{mission.mission_id}_validated.json"
    os.makedirs("./logs", exist_ok=True)
    with open(mission_path, "w") as f:
        _json.dump(mission.model_dump(), f, indent=2)
    print(f"\n  💾 Validated JSON saved to {mission_path}")

    if dry_run:
        print("\n  🔍 DRY RUN — Skipping execution")
        return

    # ── Step 3: Execution ─────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print("  STEP 3 — DETERMINISTIC EXECUTOR")
    print(f"{'='*60}")
    print("  The LLM is now OUT of the loop. Executing validated JSON only.\n")

    if multi and mission.agents:
        import threading
        threads = []
        # Pre-compute the formation waypoints for each agent
        try:
            agent_waypoints_list = compute_formation_waypoints(mission)
            agent_waypoints_map = {aw.vehicle_id: aw.waypoints for aw in agent_waypoints_list}
        except Exception as e:
            logger.error(f"[Formation] Failed to compute formation waypoints: {e}")
            agent_waypoints_map = {}

        for agent in mission.agents:
            port = MAVSDK_PORT_MAP.get(agent.vehicle_id, 14540)
            print(f"  🚁 Launching executor for {agent.vehicle_id} on port {port}")

            # Build a per-agent mission
            from schemas.mission_v1 import MissionV1
            wps = agent_waypoints_map.get(agent.vehicle_id, agent.waypoints if agent.waypoints else mission.waypoints)
            agent_mission = MissionV1(
                mission_id=f"{mission.mission_id}_{agent.vehicle_id}",
                vehicle_id=agent.vehicle_id,
                description=f"{mission.description} [{agent.vehicle_id}]",
                repeat=mission.repeat,
                default_altitude_m=mission.default_altitude_m,
                default_speed_mps=mission.default_speed_mps,
                waypoints=wps,
                return_to_home=mission.return_to_home,
                constraints=mission.constraints,
            )
            # Compute a unique gRPC port for each agent to avoid port collisions in C++ mavsdk_server
            grpc_port = 50051 + list(MAVSDK_PORT_MAP.keys()).index(agent.vehicle_id)
            t = threading.Thread(
                target=execute_mission,
                args=(agent_mission,),
                kwargs={"mavsdk_port": port, "mavsdk_server_port": grpc_port},
                daemon=True,
            )
            threads.append(t)

        for t in threads:
            t.start()
        for t in threads:
            t.join()
    else:
        port = MAVSDK_PORT_MAP.get(mission.vehicle_id, 14540)
        execute_mission(mission, mavsdk_port=port)

    print(f"\n{'='*60}")
    print("  🏁 MISSION COMPLETE")
    print(f"{'='*60}\n")


def main():
    parser = argparse.ArgumentParser(
        description="Omokai Robotics — NL → Mission Executor",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument("prompt", help="Natural-language operator command")
    parser.add_argument(
        "--provider",
        choices=["gemini", "openai", "ollama", "mock"],
        default=os.environ.get("LLM_PROVIDER", "gemini" if os.environ.get("GEMINI_API_KEY") else "mock"),
        help="LLM provider (default: gemini if key present, else mock, or set LLM_PROVIDER env var)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Plan and validate but do not execute",
    )
    parser.add_argument(
        "--multi",
        action="store_true",
        help="Enable multi-agent execution (spawns one thread per agent)",
    )
    args = parser.parse_args()

    run_pipeline(
        prompt=args.prompt,
        provider=args.provider,
        dry_run=args.dry_run,
        multi=args.multi,
    )


if __name__ == "__main__":
    main()
