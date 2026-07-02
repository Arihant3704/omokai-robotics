"""
Quick end-to-end smoke test for the full pipeline (validator + executor flow)
WITHOUT needing a live LLM API key or MAVSDK connection.

Simulates what the CLI does: raw JSON → validate → print result.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from validator import validate_mission
import json

SAMPLE_MISSIONS = [
    {
        "name": "Patrol loop x2",
        "payload": {
            "vehicle_id": "drone_1",
            "description": "Patrol perimeter twice at 15m",
            "repeat": 2,
            "default_altitude_m": 15.0,
            "default_speed_mps": 5.0,
            "waypoints": [
                {"lat": 47.3977, "lon": 8.5456, "alt_m": 15.0, "action": "fly_to"},
                {"lat": 47.3980, "lon": 8.5460, "alt_m": 15.0, "action": "fly_to"},
                {"lat": 47.3977, "lon": 8.5450, "alt_m": 15.0, "action": "fly_to"},
            ],
            "return_to_home": True,
        }
    },
    {
        "name": "Vision tracking",
        "payload": {
            "vehicle_id": "drone_1",
            "description": "Find and follow person",
            "repeat": 1,
            "default_altitude_m": 20.0,
            "default_speed_mps": 3.0,
            "waypoints": [
                {"lat": 47.3977, "lon": 8.5456, "alt_m": 20.0, "action": "fly_to"},
            ],
            "track_target": "person",
            "follow_on_detect": True,
        }
    },
    {
        "name": "Multi-agent wedge",
        "payload": {
            "vehicle_id": "drone_1",
            "description": "Three drones in wedge",
            "formation": "wedge",
            "agents": [
                {"vehicle_id": "drone_1", "role": "leader", "waypoints": [
                    {"lat": 47.3977, "lon": 8.5456, "alt_m": 20.0, "action": "fly_to"},
                ]},
                {"vehicle_id": "drone_2", "role": "follower"},
                {"vehicle_id": "drone_3", "role": "follower"},
            ],
        }
    },
]

if __name__ == "__main__":
    print("\n" + "="*60)
    print("  Omokai Pipeline Smoke Test")
    print("="*60)
    all_passed = True
    for m in SAMPLE_MISSIONS:
        result = validate_mission(m["payload"])
        status = "✅ PASS" if result.ok else "❌ FAIL"
        print(f"  {status}  {m['name']}")
        if not result.ok:
            for e in result.errors:
                print(f"         → {e}")
            all_passed = False
        else:
            print(f"         mission_id: {result.mission.mission_id[:8]}...")

    print("="*60)
    print(f"  Result: {'ALL PASSED ✅' if all_passed else 'SOME FAILED ❌'}")
    print("="*60 + "\n")
    sys.exit(0 if all_passed else 1)
