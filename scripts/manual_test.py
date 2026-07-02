"""
Omokai — Manual MAVSDK Flight Test (Day-2 deliverable)
Performs the canonical arm → takeoff → fly square → land sequence.
Run after: docker compose up -d px4-sitl-1

Usage:
    python scripts/manual_test.py              # default port 14580
    python scripts/manual_test.py --port 14580
    python scripts/manual_test.py --altitude 10 --side 20
"""
import asyncio
import argparse
import logging
import sys
import os

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(message)s")
logger = logging.getLogger("manual_test")

# Square leg length and altitude (overridable via CLI)
DEFAULT_ALTITUDE_M  = 15.0
DEFAULT_SIDE_M      = 30.0   # metres per leg of the square
DEFAULT_SPEED_MPS   = 5.0
DEFAULT_PORT        = 14580
HOME_LAT            = 47.3977419
HOME_LON            = 8.5455935


def _offset_latlon(lat, lon, dx_m, dy_m):
    """Offset lat/lon by dx_m east, dy_m north."""
    import math
    R = 6_371_000.0
    new_lat = lat + (dy_m / R) * (180 / math.pi)
    new_lon = lon + (dx_m / (R * math.cos(math.radians(lat)))) * (180 / math.pi)
    return new_lat, new_lon


async def fly_square(port: int, altitude: float, side: float, speed: float):
    try:
        from mavsdk import System
        from mavsdk.mission import MissionItem, MissionPlan
    except ImportError:
        logger.error("mavsdk not installed — run: pip install mavsdk")
        sys.exit(1)

    px4_host = os.environ.get("PX4_HOST", "127.0.0.1")
    address_mode = os.environ.get("PX4_ADDRESS_MODE", "udpout")
    address = f"{address_mode}://{px4_host}:{port}"
    if address_mode == "udp" and not px4_host:
        address = f"udp://:{port}"
    elif address_mode == "udp" and px4_host == "127.0.0.1":
        address = f"udp://:{port}"
    logger.info(f"Connecting to PX4 SITL at {address}")

    drone = System(port=50051)
    await drone.connect(system_address=address)

    logger.info("Waiting for connection...")
    async for state in drone.core.connection_state():
        if state.is_connected:
            logger.info("✅ Connected")
            break

    logger.info("Waiting for GPS lock...")
    async for health in drone.telemetry.health():
        if health.is_global_position_ok and health.is_home_position_ok:
            logger.info("✅ GPS lock")
            break

    # Build a square: NE corner → SE → SW → NW → home
    corners = [
        _offset_latlon(HOME_LAT, HOME_LON,    side,   side),  # NE
        _offset_latlon(HOME_LAT, HOME_LON,    side,  -side),  # SE
        _offset_latlon(HOME_LAT, HOME_LON,   -side,  -side),  # SW
        _offset_latlon(HOME_LAT, HOME_LON,   -side,   side),  # NW
    ]
    items = [
        MissionItem(
            latitude_deg=lat, longitude_deg=lon,
            relative_altitude_m=altitude, speed_m_s=speed,
            is_fly_through=True,
            gimbal_pitch_deg=float("nan"), gimbal_yaw_deg=float("nan"),
            camera_action=MissionItem.CameraAction.NONE,
            loiter_time_s=float("nan"), camera_photo_interval_s=float("nan"),
            acceptance_radius_m=float("nan"), yaw_deg=float("nan"),
            camera_photo_distance_m=float("nan"),
            vehicle_action=MissionItem.VehicleAction.NONE,
        )
        for lat, lon in corners
    ]

    logger.info(f"Uploading square mission: {len(items)} waypoints @ {altitude}m / {speed}m·s⁻¹")
    await drone.mission.upload_mission(MissionPlan(items))
    await drone.mission.set_return_to_launch_after_mission(True)

    logger.info("Arming...")
    await drone.action.arm()
    logger.info("✅ Armed")

    logger.info(f"Taking off to {altitude} m...")
    await drone.action.set_takeoff_altitude(altitude)
    await drone.action.takeoff()
    await asyncio.sleep(12)

    logger.info("🚁 Starting square mission...")
    await drone.mission.start_mission()

    async for progress in drone.mission.mission_progress():
        logger.info(f"  Waypoint {progress.current}/{progress.total}")
        if progress.current == progress.total:
            logger.info("✅ Square complete")
            break

    logger.info("Returning to home and landing...")
    await drone.action.return_to_launch()
    await asyncio.sleep(15)
    logger.info("🏁 Manual test COMPLETE")


def main():
    parser = argparse.ArgumentParser(description="Omokai MAVSDK manual flight test (square pattern)")
    parser.add_argument("--port",     type=int,   default=DEFAULT_PORT,       help="PX4 SITL UDP port (default: 14580)")
    parser.add_argument("--altitude", type=float, default=DEFAULT_ALTITUDE_M, help="Takeoff altitude in metres (default: 15)")
    parser.add_argument("--side",     type=float, default=DEFAULT_SIDE_M,     help="Square side length in metres (default: 30)")
    parser.add_argument("--speed",    type=float, default=DEFAULT_SPEED_MPS,  help="Flight speed in m/s (default: 5)")
    args = parser.parse_args()

    print(f"\n{'='*50}")
    print(f"  Omokai Manual Flight Test")
    print(f"  Port     : {args.port}")
    print(f"  Altitude : {args.altitude} m")
    print(f"  Square   : {args.side} m per leg")
    print(f"  Speed    : {args.speed} m/s")
    print(f"{'='*50}\n")

    asyncio.run(fly_square(args.port, args.altitude, args.side, args.speed))


if __name__ == "__main__":
    main()
