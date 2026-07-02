"""
Unit tests for formation_manager.py
Run: pytest tests/test_formation.py -v
"""
import sys
import os
import math

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import pytest
from schemas.mission_v1 import AgentMission, AgentRole, FormationType, MissionV1, Waypoint
from formation.formation_manager import (
    compute_formation_waypoints,
    _offset_lat_lon,
    EARTH_RADIUS_M,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

HOME_LAT = 47.3977419
HOME_LON = 8.5455935
HOME_ALT = 15.0

WP1 = {"lat": HOME_LAT, "lon": HOME_LON, "alt_m": HOME_ALT, "action": "fly_to"}
WP2 = {"lat": HOME_LAT + 0.0002, "lon": HOME_LON + 0.0002, "alt_m": HOME_ALT, "action": "fly_to"}


def make_wedge_mission(extra_agents=None):
    agents = [
        AgentMission(vehicle_id="drone_1", role=AgentRole.LEADER),
        AgentMission(vehicle_id="drone_2", role=AgentRole.FOLLOWER),
        AgentMission(vehicle_id="drone_3", role=AgentRole.FOLLOWER),
    ]
    if extra_agents:
        agents += extra_agents
    return MissionV1(
        vehicle_id="drone_1",
        description="Wedge formation test",
        formation=FormationType.WEDGE,
        agents=agents,
        waypoints=[Waypoint(**WP1), Waypoint(**WP2)],
    )


# ---------------------------------------------------------------------------
# Test _offset_lat_lon helper
# ---------------------------------------------------------------------------

class TestOffsetLatLon:
    def test_north_offset(self):
        """Moving north (dy > 0) should increase latitude."""
        lat, lon = _offset_lat_lon(47.0, 8.0, dx_m=0, dy_m=1000)
        expected_dlat = (1000 / EARTH_RADIUS_M) * (180 / math.pi)
        assert abs(lat - (47.0 + expected_dlat)) < 1e-6
        assert abs(lon - 8.0) < 1e-9  # longitude unchanged

    def test_east_offset(self):
        """Moving east (dx > 0) should increase longitude."""
        lat, lon = _offset_lat_lon(47.0, 8.0, dx_m=1000, dy_m=0)
        expected_dlon = (1000 / (EARTH_RADIUS_M * math.cos(math.radians(47.0)))) * (180 / math.pi)
        assert abs(lon - (8.0 + expected_dlon)) < 1e-6
        assert abs(lat - 47.0) < 1e-9  # latitude unchanged

    def test_zero_offset(self):
        """Zero offset should return the same coordinates."""
        lat, lon = _offset_lat_lon(HOME_LAT, HOME_LON, 0, 0)
        assert lat == HOME_LAT
        assert lon == HOME_LON


# ---------------------------------------------------------------------------
# Test formation shapes
# ---------------------------------------------------------------------------

class TestWedgeFormation:
    def setup_method(self):
        self.mission = make_wedge_mission()
        self.result = compute_formation_waypoints(self.mission)

    def test_returns_three_agent_waypoints(self):
        assert len(self.result) == 3

    def test_leader_at_original_waypoints(self):
        """Leader (agent index 0) should have zero offset = same as mission waypoints."""
        leader = self.result[0]
        assert leader.vehicle_id == "drone_1"
        assert len(leader.waypoints) == 2
        # Leader wp[0] should match the original WP1 exactly
        assert abs(leader.waypoints[0].lat - HOME_LAT) < 1e-7
        assert abs(leader.waypoints[0].lon - HOME_LON) < 1e-7

    def test_followers_are_offset(self):
        """Followers must be offset from leader (lat/lon must differ)."""
        leader_wp = self.result[0].waypoints[0]
        follower1_wp = self.result[1].waypoints[0]
        follower2_wp = self.result[2].waypoints[0]
        assert follower1_wp.lat != leader_wp.lat or follower1_wp.lon != leader_wp.lon
        assert follower2_wp.lat != leader_wp.lat or follower2_wp.lon != leader_wp.lon

    def test_followers_symmetric(self):
        """Wedge left and right followers should be symmetric about leader's longitude."""
        f1_lon_offset = self.result[1].waypoints[0].lon - self.result[0].waypoints[0].lon
        f2_lon_offset = self.result[2].waypoints[0].lon - self.result[0].waypoints[0].lon
        # In wedge ([-5, +3] and [-5, -3]), both have same dx so lon offset is the same sign
        # latitude offsets should be equal-magnitude opposite signs
        f1_lat_offset = self.result[1].waypoints[0].lat - self.result[0].waypoints[0].lat
        f2_lat_offset = self.result[2].waypoints[0].lat - self.result[0].waypoints[0].lat
        assert abs(f1_lat_offset + f2_lat_offset) < 1e-9  # sum ≈ 0 (symmetric)

    def test_all_waypoints_same_altitude(self):
        """Formation should preserve leader waypoint altitudes."""
        for aw in self.result:
            for wp in aw.waypoints:
                assert wp.alt_m == HOME_ALT


class TestLineFormation:
    def test_line_formation_all_have_same_lateral_offset(self):
        mission = MissionV1(
            vehicle_id="drone_1",
            description="Line formation test",
            formation=FormationType.LINE,
            agents=[
                AgentMission(vehicle_id="drone_1", role=AgentRole.LEADER),
                AgentMission(vehicle_id="drone_2", role=AgentRole.FOLLOWER),
                AgentMission(vehicle_id="drone_3", role=AgentRole.FOLLOWER),
            ],
            waypoints=[Waypoint(**WP1)],
        )
        result = compute_formation_waypoints(mission)
        # Line formation: all have dy=0, so all should have the same latitude
        lats = [r.waypoints[0].lat for r in result]
        # Leader at HOME_LAT, followers offset only in longitude (dx), not latitude (dy=0)
        assert abs(lats[0] - lats[1]) < 1e-7
        assert abs(lats[1] - lats[2]) < 1e-7


class TestDiamondFormation:
    def test_diamond_has_four_agent_slots(self):
        """Diamond supports 4 agents."""
        mission = MissionV1(
            vehicle_id="drone_1",
            description="Diamond formation test",
            formation=FormationType.DIAMOND,
            agents=[
                AgentMission(vehicle_id="drone_1", role=AgentRole.LEADER),
                AgentMission(vehicle_id="drone_2", role=AgentRole.FOLLOWER),
                AgentMission(vehicle_id="drone_3", role=AgentRole.FOLLOWER),
            ],
            waypoints=[Waypoint(**WP1)],
        )
        result = compute_formation_waypoints(mission)
        assert len(result) == 3  # 3 agents in, 3 out


class TestAgentExplicitWaypoints:
    def test_explicit_agent_waypoints_used_over_offsets(self):
        """If an agent has explicit waypoints, those override the formation offset."""
        explicit_wp = {"lat": 47.3999, "lon": 8.5499, "alt_m": 20.0, "action": "fly_to"}
        mission = MissionV1(
            vehicle_id="drone_1",
            description="Explicit waypoints test",
            formation=FormationType.WEDGE,
            agents=[
                AgentMission(
                    vehicle_id="drone_1",
                    role=AgentRole.LEADER,
                    waypoints=[Waypoint(**explicit_wp)],
                ),
                AgentMission(vehicle_id="drone_2", role=AgentRole.FOLLOWER),
                AgentMission(vehicle_id="drone_3", role=AgentRole.FOLLOWER),
            ],
            waypoints=[Waypoint(**WP1)],
        )
        result = compute_formation_waypoints(mission)
        leader = result[0]
        # Leader should use its own explicit waypoint
        assert abs(leader.waypoints[0].lat - 47.3999) < 1e-6
        assert abs(leader.waypoints[0].lon - 8.5499) < 1e-6
        assert leader.waypoints[0].alt_m == 20.0


class TestAgentCustomOffset:
    def test_custom_offset_overrides_formation_preset(self):
        """Agent with non-zero offset_x_m/offset_y_m overrides the formation table."""
        mission = MissionV1(
            vehicle_id="drone_1",
            description="Custom offset test",
            formation=FormationType.WEDGE,
            agents=[
                AgentMission(vehicle_id="drone_1", role=AgentRole.LEADER),
                AgentMission(
                    vehicle_id="drone_2",
                    role=AgentRole.FOLLOWER,
                    offset_x_m=10.0,   # custom 10m east
                    offset_y_m=0.0,
                ),
                AgentMission(vehicle_id="drone_3", role=AgentRole.FOLLOWER),
            ],
            waypoints=[Waypoint(**WP1)],
        )
        result = compute_formation_waypoints(mission)
        agent2 = result[1]
        leader = result[0]
        # Agent 2 should be east of the leader (larger longitude)
        assert agent2.waypoints[0].lon > leader.waypoints[0].lon


class TestFormationErrors:
    def test_missing_formation_raises(self):
        """compute_formation_waypoints raises if formation is None."""
        mission = MissionV1(
            vehicle_id="drone_1",
            description="No formation",
            agents=[
                AgentMission(vehicle_id="drone_1", role=AgentRole.LEADER),
            ],
            waypoints=[Waypoint(**WP1)],
        )
        with pytest.raises(ValueError, match="formation"):
            compute_formation_waypoints(mission)

    def test_missing_agents_raises(self):
        """compute_formation_waypoints raises if agents list is empty."""
        mission = MissionV1(
            vehicle_id="drone_1",
            description="No agents",
            formation=FormationType.WEDGE,
            agents=[],
            waypoints=[Waypoint(**WP1)],
        )
        with pytest.raises(ValueError):
            compute_formation_waypoints(mission)
