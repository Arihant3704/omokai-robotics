"""
Formation Manager — Multi-Agent Coordinate Computation
Computes absolute waypoints for follower drones given leader waypoints + offsets.
Used by the multi-agent executor to keep formation geometry consistent.

Reference: Inspired by PX4_Swarm_Controller (artastier/PX4_Swarm_Controller, MIT)
"""

from __future__ import annotations

import math
import logging
from dataclasses import dataclass
from typing import List

try:
    from schemas.mission_v1 import AgentMission, MissionV1, Waypoint
except ImportError:
    from mission_control.schemas.mission_v1 import AgentMission, MissionV1, Waypoint

logger = logging.getLogger(__name__)

# WGS-84 constants
EARTH_RADIUS_M = 6_371_000.0


def _offset_lat_lon(lat: float, lon: float, dx_m: float, dy_m: float):
    """
    Offset a lat/lon by dx_m (east) and dy_m (north) metres.
    Returns new (lat, lon).
    """
    new_lat = lat + (dy_m / EARTH_RADIUS_M) * (180.0 / math.pi)
    new_lon = lon + (dx_m / (EARTH_RADIUS_M * math.cos(math.radians(lat)))) * (180.0 / math.pi)
    return new_lat, new_lon


# Formation offset definitions (relative to leader, NED frame)
# Each value is (x_m east/west, y_m north/south)
FORMATION_OFFSETS = {
    "wedge": [
        (0.0, 0.0),      # leader
        (-5.0, 3.0),     # follower left
        (-5.0, -3.0),    # follower right
    ],
    "line": [
        (0.0, 0.0),
        (-5.0, 0.0),
        (-10.0, 0.0),
    ],
    "diamond": [
        (0.0, 0.0),
        (-4.0, 4.0),
        (-4.0, -4.0),
        (-8.0, 0.0),
    ],
    "column": [
        (0.0, 0.0),
        (0.0, -5.0),
        (0.0, -10.0),
    ],
}


@dataclass
class AgentWaypoints:
    vehicle_id: str
    waypoints: List[Waypoint]


def compute_formation_waypoints(mission: MissionV1) -> List[AgentWaypoints]:
    """
    Given a mission with a formation and agents, compute absolute waypoints
    for each agent based on the leader path + formation offsets.

    Args:
        mission: Validated MissionV1 with formation + agents populated.

    Returns:
        List of AgentWaypoints, one per agent, with absolute GPS coordinates.
    """
    if not mission.agents or not mission.formation:
        raise ValueError("Formation waypoint computation requires mission.formation and mission.agents")

    formation_name = mission.formation.value
    offsets = FORMATION_OFFSETS.get(formation_name)
    if not offsets:
        raise ValueError(f"Unknown formation: {formation_name}")

    # Leader waypoints = mission waypoints (or first agent's waypoints)
    leader_wps = mission.waypoints
    if not leader_wps and mission.agents[0].waypoints:
        leader_wps = mission.agents[0].waypoints

    if not leader_wps:
        raise ValueError("No leader waypoints found in mission")

    results: List[AgentWaypoints] = []

    for i, agent in enumerate(mission.agents):
        if i >= len(offsets):
            logger.warning(f"Formation '{formation_name}' has no offset for agent index {i}, using (0,0)")
            dx, dy = 0.0, 0.0
        else:
            dx, dy = offsets[i]

        # Override with agent-specific offset if provided
        if agent.offset_x_m != 0.0 or agent.offset_y_m != 0.0:
            dx, dy = agent.offset_x_m, agent.offset_y_m

        if agent.waypoints:
            # Agent has explicit waypoints — use those
            computed_wps = agent.waypoints
        else:
            # Offset the leader waypoints
            computed_wps = []
            for wp in leader_wps:
                new_lat, new_lon = _offset_lat_lon(wp.lat, wp.lon, dx, dy)
                computed_wps.append(Waypoint(
                    lat=new_lat,
                    lon=new_lon,
                    alt_m=wp.alt_m,
                    action=wp.action,
                    hover_sec=wp.hover_sec,
                ))

        results.append(AgentWaypoints(
            vehicle_id=agent.vehicle_id,
            waypoints=computed_wps,
        ))
        logger.info(
            f"[Formation] Agent {agent.vehicle_id} ({agent.role.value}) — "
            f"offset ({dx:.1f}m E, {dy:.1f}m N) — {len(computed_wps)} waypoints"
        )

    return results
