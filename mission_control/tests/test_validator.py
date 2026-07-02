"""
Unit tests for the Omokai validator.
Run: pytest tests/test_validator.py -v
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from validator import validate_mission

# ── Valid missions ────────────────────────────────────────────────────────────

VALID_PATROL = {
    "vehicle_id": "drone_1",
    "description": "Patrol perimeter loop x2",
    "repeat": 2,
    "default_altitude_m": 15.0,
    "default_speed_mps": 5.0,
    "waypoints": [
        {"lat": 47.3977, "lon": 8.5456, "alt_m": 15.0, "action": "fly_to"},
        {"lat": 47.3980, "lon": 8.5460, "alt_m": 15.0, "action": "fly_to"},
        {"lat": 47.3982, "lon": 8.5455, "alt_m": 15.0, "action": "fly_to"},
    ],
    "return_to_home": True,
}

VALID_VISION = {
    **VALID_PATROL,
    "track_target": "person",
    "follow_on_detect": True,
    "detection_confidence_threshold": 0.6,
}

VALID_NAV = {
    "vehicle_id": "turtlebot_1",
    "description": "Navigate to pose in map frame",
    "navigate_to_pose": {"x": 3.0, "y": -1.5, "frame": "map"},
    "waypoints": [],
}

VALID_MULTIAGENT = {
    "vehicle_id": "drone_1",
    "description": "Wedge sweep",
    "formation": "wedge",
    "agents": [
        {"vehicle_id": "drone_1", "role": "leader", "waypoints": [
            {"lat": 47.3977, "lon": 8.5456, "alt_m": 20.0, "action": "fly_to"},
        ]},
        {"vehicle_id": "drone_2", "role": "follower", "offset_x_m": -5, "offset_y_m": 3},
        {"vehicle_id": "drone_3", "role": "follower", "offset_x_m": -5, "offset_y_m": -3},
    ],
}


class TestValidMissions:
    def test_patrol_loop(self):
        r = validate_mission(VALID_PATROL)
        assert r.ok
        assert r.mission.repeat == 2

    def test_vision_tracking(self):
        r = validate_mission(VALID_VISION)
        assert r.ok
        assert r.mission.track_target == "person"
        assert r.mission.follow_on_detect is True

    def test_nav_to_pose(self):
        r = validate_mission(VALID_NAV)
        assert r.ok
        assert r.mission.navigate_to_pose["frame"] == "map"

    def test_multiagent_formation(self):
        r = validate_mission(VALID_MULTIAGENT)
        assert r.ok
        assert len(r.mission.agents) == 3

    def test_json_string_input(self):
        import json
        r = validate_mission(json.dumps(VALID_PATROL))
        assert r.ok


# ── Invalid missions ─────────────────────────────────────────────────────────

class TestInvalidMissions:
    def test_altitude_too_high(self):
        bad = {**VALID_PATROL, "waypoints": [
            {"lat": 47.3977, "lon": 8.5456, "alt_m": 999.0, "action": "fly_to"},
        ]}
        r = validate_mission(bad)
        assert not r.ok

    def test_altitude_too_low(self):
        bad = {**VALID_PATROL, "waypoints": [
            {"lat": 47.3977, "lon": 8.5456, "alt_m": 0.5, "action": "fly_to"},
        ]}
        r = validate_mission(bad)
        assert not r.ok

    def test_speed_too_high(self):
        bad = {**VALID_PATROL, "default_speed_mps": 99.0}
        r = validate_mission(bad)
        assert not r.ok

    def test_repeat_too_many(self):
        bad = {**VALID_PATROL, "repeat": 100}
        r = validate_mission(bad)
        assert not r.ok

    def test_unregistered_vehicle(self):
        bad = {**VALID_PATROL, "vehicle_id": "rogue_drone"}
        r = validate_mission(bad)
        assert not r.ok

    def test_follow_without_target(self):
        bad = {**VALID_PATROL, "follow_on_detect": True, "track_target": None}
        r = validate_mission(bad)
        assert not r.ok

    def test_empty_mission_no_goals(self):
        bad = {"vehicle_id": "drone_1", "waypoints": [], "agents": []}
        r = validate_mission(bad)
        assert not r.ok

    def test_invalid_nav_frame(self):
        bad = {
            "vehicle_id": "turtlebot_1",
            "navigate_to_pose": {"x": 1.0, "y": 1.0, "frame": "world"},
        }
        r = validate_mission(bad)
        assert not r.ok

    def test_bad_json_string(self):
        r = validate_mission("{not valid json!!}")
        assert not r.ok

    def test_missing_waypoints_fields(self):
        bad = {**VALID_PATROL, "waypoints": [{"lat": 47.39}]}  # missing lon, alt
        r = validate_mission(bad)
        assert not r.ok
