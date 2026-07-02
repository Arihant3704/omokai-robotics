"""
MAVSDK connection test + quick takeoff/land.
Run after: docker compose up -d px4-sitl-1
"""
import asyncio
import sys

async def run():
    try:
        from mavsdk import System
    except ImportError:
        print("ERROR: mavsdk not installed")
        sys.exit(1)

    drone = System()
    # PX4 offboard link sends MAVLink TO host:14540 (bridge gateway).
    # With docker-proxy removed, MAVSDK can bind 14540 and receive PX4 heartbeats.
    print("[Test] Listening on udpin://0.0.0.0:14540 (PX4 sends to host:14540)...")
    await drone.connect(system_address="udpin://0.0.0.0:14540")

    print("[Test] Waiting for connection...")
    async for state in drone.core.connection_state():
        if state.is_connected:
            print(f"[Test] ✅ Connected!")
            break

    print("[Test] Waiting for GPS lock...")
    async for health in drone.telemetry.health():
        if health.is_global_position_ok and health.is_home_position_ok:
            print("[Test] ✅ GPS lock acquired")
            break

    print("[Test] Arming...")
    await drone.action.arm()
    print("[Test] ✅ Armed")

    print("[Test] Taking off to 5m...")
    await drone.action.set_takeoff_altitude(5.0)
    await drone.action.takeoff()

    await asyncio.sleep(8)

    print("[Test] Landing...")
    await drone.action.land()
    await asyncio.sleep(5)

    print("[Test] 🏁 Test COMPLETE — MAVSDK→PX4 SITL connection verified!")

if __name__ == "__main__":
    asyncio.run(run())
