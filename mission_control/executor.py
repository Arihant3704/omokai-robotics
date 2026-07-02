"""
Omokai Deterministic Executor
Reads a validated MissionV1 object and issues concrete MAVLink commands
via MAVSDK-Python. The LLM is NEVER called again after this point.
Same JSON always produces the same flight behaviour.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from schemas.mission_v1 import MissionV1, Waypoint

logger = logging.getLogger(__name__)

LOG_DIR = Path(os.environ.get("LOG_DIR", "./logs"))
LOG_DIR.mkdir(parents=True, exist_ok=True)


def _log_event(mission_id: str, event: str, data: dict = None):
    """Append a structured JSON log line for auditing."""
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "mission_id": mission_id,
        "event": event,
        **(data or {}),
    }
    log_path = LOG_DIR / f"{mission_id}.jsonl"
    with open(log_path, "a") as f:
        f.write(json.dumps(record) + "\n")
    logger.info(f"[Executor] {event} {data or ''}")


async def _fly_mission(mission: MissionV1, mavsdk_port: int = 14540, mavsdk_server_port: int = 50051):
    """Core MAVSDK async flight routine."""
    try:
        from mavsdk import System
        from mavsdk.mission import MissionItem, MissionPlan
    except ImportError:
        raise ImportError("mavsdk not installed. Run: pip install mavsdk")

    # PX4 SITL sends MAVLink heartbeats to remote port 14540 (the bridge gateway on the host).
    # MAVSDK listens (udpin) on that port to receive them. PX4 then uses the reply address
    # to establish bidirectional communication.
    # When running inside Docker: MAVSDK_PORT should be 14540 and the container must
    # expose its own outbound path (or use socat/routing). For host-side runs, 14540 works.
    px4_host = os.environ.get("PX4_HOST", "127.0.0.1")
    if px4_host == "px4-sitl-1":
        if mission.vehicle_id == "drone_2":
            px4_host = "px4-sitl-2"
        elif mission.vehicle_id == "drone_3":
            px4_host = "px4-sitl-3"
    address_mode = os.environ.get("PX4_ADDRESS_MODE", "udpout")
    drone = System(port=mavsdk_server_port)
    if address_mode == "udp":
        address = f"udp://:{mavsdk_port}"
    else:
        address = f"{address_mode}://{px4_host}:{mavsdk_port}"
    logger.info(f"Connecting to PX4 SITL at {address}")
    await drone.connect(system_address=address)

    _log_event(mission.mission_id, "connecting", {"address": address})

    # Wait for connection
    async for state in drone.core.connection_state():
        if state.is_connected:
            logger.info("[Executor] ✅ Connected to drone")
            _log_event(mission.mission_id, "connected")
            break

    # Wait for GPS fix
    logger.info("[Executor] Waiting for GPS lock...")
    async for health in drone.telemetry.health():
        if health.is_global_position_ok and health.is_home_position_ok:
            logger.info("[Executor] ✅ GPS lock acquired")
            _log_event(mission.mission_id, "gps_locked")
            break

    # Build MAVSDK mission items
    mission_items = []
    for rep in range(mission.repeat):
        for wp in mission.waypoints:
            item = MissionItem(
                latitude_deg=wp.lat,
                longitude_deg=wp.lon,
                relative_altitude_m=wp.alt_m,
                speed_m_s=mission.default_speed_mps,
                is_fly_through=True,
                gimbal_pitch_deg=float("nan"),
                gimbal_yaw_deg=float("nan"),
                camera_action=MissionItem.CameraAction.NONE,
                loiter_time_s=wp.hover_sec or float("nan"),
                camera_photo_interval_s=float("nan"),
                acceptance_radius_m=float("nan"),
                yaw_deg=float("nan"),
                camera_photo_distance_m=float("nan"),
                vehicle_action=MissionItem.VehicleAction.NONE,
            )
            mission_items.append(item)

    if mission.return_to_home:
        # Final waypoint back to home (PX4 handles RTH)
        pass

    mission_plan = MissionPlan(mission_items)

    # Upload mission
    logger.info(f"[Executor] Uploading {len(mission_items)} waypoints (repeat={mission.repeat})")
    _log_event(mission.mission_id, "mission_upload", {"waypoint_count": len(mission_items)})
    await drone.mission.upload_mission(mission_plan)

    # Arm
    logger.info("[Executor] Arming...")
    _log_event(mission.mission_id, "arming")
    await drone.action.arm()

    # Takeoff to default altitude first
    logger.info(f"[Executor] Taking off to {mission.default_altitude_m}m")
    _log_event(mission.mission_id, "takeoff", {"altitude_m": mission.default_altitude_m})
    await drone.action.set_takeoff_altitude(mission.default_altitude_m)
    await drone.action.takeoff()
    await asyncio.sleep(10)  # Wait for stable hover

    # Start mission
    logger.info("[Executor] 🚁 Starting mission...")
    _log_event(mission.mission_id, "mission_start")
    await drone.mission.start_mission()

    # Monitor until complete
    async for mission_progress in drone.mission.mission_progress():
        _log_event(mission.mission_id, "waypoint_progress", {
            "current": mission_progress.current,
            "total": mission_progress.total,
        })
        logger.info(
            f"[Executor] Waypoint {mission_progress.current}/{mission_progress.total}"
        )
        if mission_progress.current == mission_progress.total:
            logger.info("[Executor] ✅ Mission complete")
            _log_event(mission.mission_id, "mission_complete")
            break

    # Land or RTH
    if mission.return_to_home:
        logger.info("[Executor] Returning to home...")
        _log_event(mission.mission_id, "return_to_home")
        await drone.action.return_to_launch()
    else:
        logger.info("[Executor] Landing...")
        _log_event(mission.mission_id, "land")
        await drone.action.land()

    await asyncio.sleep(5)
    _log_event(mission.mission_id, "landed")
    logger.info("[Executor] 🏁 Flight complete")


async def _navigate_to_pose(mission: MissionV1):
    """Nav2 navigation for ground robot (TurtleBot3 / SLAM path)."""
    try:
        import rclpy
        from rclpy.node import Node
        from rclpy.action import ActionClient
        from nav2_msgs.action import NavigateToPose
        from geometry_msgs.msg import PoseStamped
    except ImportError:
        raise ImportError("rclpy or nav2_msgs not available. Ensure ROS 2 is sourced.")

    nav_goal = mission.navigate_to_pose
    logger.info(f"[Executor] Navigating to pose: {nav_goal}")
    _log_event(mission.mission_id, "navigate_to_pose", nav_goal)

    rclpy.init()
    node = Node("omokai_executor")
    client = ActionClient(node, NavigateToPose, "navigate_to_pose")
    client.wait_for_server()

    goal = NavigateToPose.Goal()
    goal.pose = PoseStamped()
    goal.pose.header.frame_id = nav_goal.get("frame", "map")
    goal.pose.pose.position.x = float(nav_goal.get("x", 0.0))
    goal.pose.pose.position.y = float(nav_goal.get("y", 0.0))
    goal.pose.pose.orientation.w = 1.0  # Face forward

    future = client.send_goal_async(goal)
    rclpy.spin_until_future_complete(node, future)
    goal_handle = future.result()
    result_future = goal_handle.get_result_async()
    rclpy.spin_until_future_complete(node, result_future)

    _log_event(mission.mission_id, "navigation_complete")
    logger.info("[Executor] ✅ Navigation complete")
    rclpy.shutdown()


def execute_mission(mission: MissionV1, mavsdk_port: int = 14540, mavsdk_server_port: int = 50051):
    """
    Synchronous entry point: runs the correct executor based on mission type.
    This is deterministic — the same MissionV1 always produces the same behaviour.
    """
    _log_event(mission.mission_id, "execution_start", {
        "vehicle_id": mission.vehicle_id,
        "description": mission.description,
        "waypoint_count": len(mission.waypoints),
    })

    if mission.navigate_to_pose:
        asyncio.run(_navigate_to_pose(mission))
    else:
        asyncio.run(_fly_mission(mission, mavsdk_port=mavsdk_port, mavsdk_server_port=mavsdk_server_port))
