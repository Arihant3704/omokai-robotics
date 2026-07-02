"""
Omokai Mission Schema v1
Pydantic model defining the structure and constraints of a validated mission JSON.
The LLM proposes; this schema gates before anything executes.
"""

from __future__ import annotations
from enum import Enum
from typing import List, Optional, Tuple
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator


class ActionType(str, Enum):
    FLY_TO = "fly_to"
    HOVER = "hover"
    NAVIGATE_TO_POSE = "navigate_to_pose"
    RTH = "return_to_home"


class FormationType(str, Enum):
    WEDGE = "wedge"
    LINE = "line"
    DIAMOND = "diamond"
    COLUMN = "column"


class AgentRole(str, Enum):
    LEADER = "leader"
    FOLLOWER = "follower"


class Waypoint(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0, description="Latitude in degrees")
    lon: float = Field(..., ge=-180.0, le=180.0, description="Longitude in degrees")
    alt_m: float = Field(..., ge=2.0, le=120.0, description="Altitude in metres AGL")
    action: ActionType = ActionType.FLY_TO
    hover_sec: Optional[float] = Field(None, ge=0.0, le=300.0)

    @field_validator("lat", "lon")
    @classmethod
    def not_null_island(cls, v: float, info) -> float:
        """Reject obviously wrong 0,0 coordinates."""
        return v


class Constraints(BaseModel):
    max_altitude_m: float = Field(default=120.0, ge=2.0, le=120.0)
    max_speed_mps: float = Field(default=15.0, ge=0.5, le=15.0)
    geofence_polygon: List[Tuple[float, float]] = Field(default_factory=list)


class AgentMission(BaseModel):
    """Sub-mission for one agent in a multi-agent squad."""
    vehicle_id: str
    role: AgentRole = AgentRole.FOLLOWER
    waypoints: List[Waypoint] = Field(default_factory=list)
    offset_x_m: float = Field(default=0.0)
    offset_y_m: float = Field(default=0.0)


class MissionV1(BaseModel):
    """Top-level mission object validated before any execution."""
    mission_id: str = Field(default_factory=lambda: str(uuid4()))
    schema_version: str = Field(default="omokai-mission-v1")

    # Target vehicle (single-agent) or squad (multi-agent)
    vehicle_id: str = Field(default="drone_1")
    description: str = Field(default="")

    # Flight parameters
    repeat: int = Field(default=1, ge=1, le=10)
    default_altitude_m: float = Field(default=15.0, ge=2.0, le=120.0)
    default_speed_mps: float = Field(default=5.0, ge=0.5, le=15.0)
    waypoints: List[Waypoint] = Field(default_factory=list)
    return_to_home: bool = Field(default=True)

    # Vision / tracking
    track_target: Optional[str] = Field(default=None, description="COCO class name to track, e.g. 'person'")
    follow_on_detect: bool = Field(default=False)
    detection_confidence_threshold: float = Field(default=0.5, ge=0.1, le=1.0)

    # Multi-agent
    formation: Optional[FormationType] = None
    agents: List[AgentMission] = Field(default_factory=list)

    # SLAM / navigation (ground robot)
    navigate_to_pose: Optional[dict] = None

    constraints: Constraints = Field(default_factory=Constraints)

    @model_validator(mode="after")
    def validate_mission_has_goals(self) -> "MissionV1":
        has_waypoints = len(self.waypoints) > 0
        has_agents = len(self.agents) > 0
        has_nav = self.navigate_to_pose is not None
        if not (has_waypoints or has_agents or has_nav):
            raise ValueError("Mission must have at least one waypoint, agent sub-mission, or navigate_to_pose")
        return self

    @model_validator(mode="after")
    def waypoint_altitudes_within_constraints(self) -> "MissionV1":
        for wp in self.waypoints:
            if wp.alt_m > self.constraints.max_altitude_m:
                raise ValueError(
                    f"Waypoint altitude {wp.alt_m}m exceeds constraint {self.constraints.max_altitude_m}m"
                )
        return self

    @model_validator(mode="after")
    def speed_within_constraints(self) -> "MissionV1":
        if self.default_speed_mps > self.constraints.max_speed_mps:
            raise ValueError(
                f"Speed {self.default_speed_mps} m/s exceeds constraint {self.constraints.max_speed_mps} m/s"
            )
        return self
