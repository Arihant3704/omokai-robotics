"""
Omokai Mission Validator
Takes a raw dict from the LLM planner and validates it against the Pydantic
schema + safety rules. Returns a typed MissionV1 or raises with a clear error.
"""

from __future__ import annotations

import json
import logging
from typing import Union

from pydantic import ValidationError

from schemas.mission_v1 import MissionV1

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Safety constants (operator-configurable in production)
# ---------------------------------------------------------------------------
HARD_MAX_ALTITUDE_M = 120.0
HARD_MIN_ALTITUDE_M = 2.0
HARD_MAX_SPEED_MPS = 15.0
HARD_MAX_REPEAT = 10
REGISTERED_VEHICLES = {"drone_1", "drone_2", "drone_3", "turtlebot_1"}


class ValidationResult:
    def __init__(self, ok: bool, mission: MissionV1 | None = None, errors: list[str] | None = None):
        self.ok = ok
        self.mission = mission
        self.errors = errors or []

    def __repr__(self):
        if self.ok:
            return f"ValidationResult(ok=True, mission_id={self.mission.mission_id})"
        return f"ValidationResult(ok=False, errors={self.errors})"


def _safety_checks(mission: MissionV1) -> list[str]:
    """
    Additional safety rules beyond Pydantic schema validation.
    Returns a list of error strings (empty = all clear).
    """
    errors: list[str] = []

    # Hard altitude ceiling (double-check regardless of Pydantic)
    for wp in mission.waypoints:
        if wp.alt_m > HARD_MAX_ALTITUDE_M:
            errors.append(f"Waypoint altitude {wp.alt_m}m exceeds hard ceiling {HARD_MAX_ALTITUDE_M}m")
        if wp.alt_m < HARD_MIN_ALTITUDE_M:
            errors.append(f"Waypoint altitude {wp.alt_m}m below hard floor {HARD_MIN_ALTITUDE_M}m")

    # Hard speed ceiling
    if mission.default_speed_mps > HARD_MAX_SPEED_MPS:
        errors.append(f"Speed {mission.default_speed_mps} m/s exceeds hard limit {HARD_MAX_SPEED_MPS} m/s")

    # Repeat sanity
    if mission.repeat > HARD_MAX_REPEAT:
        errors.append(f"Repeat count {mission.repeat} exceeds hard max {HARD_MAX_REPEAT}")

    # Vehicle must be registered
    if mission.vehicle_id not in REGISTERED_VEHICLES:
        errors.append(
            f"Vehicle '{mission.vehicle_id}' is not registered. Known: {REGISTERED_VEHICLES}"
        )

    # Multi-agent: each agent vehicle must be registered
    for agent in mission.agents:
        if agent.vehicle_id not in REGISTERED_VEHICLES:
            errors.append(f"Agent vehicle '{agent.vehicle_id}' is not registered")

    # Vision: if follow_on_detect is True, track_target must be set
    if mission.follow_on_detect and not mission.track_target:
        errors.append("follow_on_detect=True requires track_target to be set")

    # navigate_to_pose: must have valid frame
    if mission.navigate_to_pose:
        frame = mission.navigate_to_pose.get("frame")
        if frame not in ("map", "odom"):
            errors.append(f"navigate_to_pose.frame must be 'map' or 'odom', got '{frame}'")

    return errors


def validate_mission(raw: Union[dict, str]) -> ValidationResult:
    """
    Validate a raw mission dict (or JSON string) from the LLM planner.

    Steps:
      1. JSON parse (if string)
      2. Pydantic schema validation
      3. Hard safety checks

    Returns:
        ValidationResult with ok=True and typed mission, or ok=False with errors.
    """
    # Step 1: Parse if string
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as e:
            return ValidationResult(ok=False, errors=[f"JSON parse error: {e}"])

    # Step 2: Pydantic validation
    try:
        mission = MissionV1.model_validate(raw)
    except ValidationError as e:
        errors = [f"{err['loc']}: {err['msg']}" for err in e.errors()]
        logger.warning(f"[Validator] Schema errors: {errors}")
        return ValidationResult(ok=False, errors=errors)

    # Step 3: Safety checks
    safety_errors = _safety_checks(mission)
    if safety_errors:
        logger.warning(f"[Validator] Safety errors: {safety_errors}")
        return ValidationResult(ok=False, errors=safety_errors)

    logger.info(f"[Validator] ✅ Mission validated: {mission.mission_id} — {mission.description}")
    return ValidationResult(ok=True, mission=mission)
