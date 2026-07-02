"""
Drone Target Follower Node
Subscribes to /omokai/detections (JSON bounding boxes from detector_node),
computes centroid error from image center, and issues MAVSDK offboard
velocity commands to yaw toward and follow the detected target.

PID-based yaw control:
  - Error = (bbox_cx - image_width/2) / image_width  ∈ [-0.5, 0.5]
  - Output = yaw_rate command in degrees/sec

Altitude hold: maintains fixed altitude; adjusts forward velocity
toward target based on bbox size (smaller = farther = move forward).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os

logger = logging.getLogger(__name__)

try:
    import rclpy
    from rclpy.node import Node
    from std_msgs.msg import String
    ROS_AVAILABLE = True
except ImportError:
    ROS_AVAILABLE = False

# PID gains (tune these in Gazebo)
YAW_KP = 30.0          # degrees/sec per unit normalized error
YAW_KI = 0.0
YAW_KD = 5.0
FORWARD_KP = 0.5       # m/s per normalized bbox size error
TARGET_BBOX_SIZE = 0.3  # target bbox width/image_width (stop at this distance)

IMAGE_WIDTH = 640
IMAGE_HEIGHT = 480
MAVSDK_PORT = int(os.environ.get("MAVSDK_PORT", "14540"))


class PIDController:
    def __init__(self, kp: float, ki: float, kd: float):
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self._integral = 0.0
        self._prev_error = 0.0

    def compute(self, error: float, dt: float) -> float:
        self._integral += error * dt
        derivative = (error - self._prev_error) / max(dt, 1e-6)
        self._prev_error = error
        return self.kp * error + self.ki * self._integral + self.kd * derivative


class FollowerNode(Node if ROS_AVAILABLE else object):
    """
    ROS 2 node that reads detection bounding boxes and commands
    the drone to follow the target via MAVSDK offboard control.
    """

    def __init__(self):
        if ROS_AVAILABLE:
            super().__init__("omokai_follower")
        self._yaw_pid = PIDController(YAW_KP, YAW_KI, YAW_KD)
        self._last_time = None
        self._latest_det = None
        self._drone = None
        self._loop = asyncio.new_event_loop()

        if ROS_AVAILABLE:
            self._det_sub = self.create_subscription(
                String, "/omokai/detections", self._detection_callback, 10
            )
            # Timer to send offboard commands at 10 Hz
            self.create_timer(0.1, self._control_loop)
        logger.info("[Follower] Node started. Waiting for detections...")

    def _detection_callback(self, msg: "String"):
        try:
            dets = json.loads(msg.data)
            if dets:
                # Use the highest-confidence detection
                self._latest_det = max(dets, key=lambda d: d["confidence"])
        except Exception as e:
            logger.error(f"[Follower] Detection parse error: {e}")

    def _control_loop(self):
        """Compute and send velocity command based on latest detection."""
        if self._latest_det is None:
            return

        import time
        now = time.time()
        dt = (now - self._last_time) if self._last_time else 0.1
        self._last_time = now

        det = self._latest_det
        cx = det["cx"]
        bbox_width = det["x2"] - det["x1"]

        # Normalized errors
        yaw_error = (cx - IMAGE_WIDTH / 2) / IMAGE_WIDTH          # [-0.5, +0.5]
        size_error = TARGET_BBOX_SIZE - (bbox_width / IMAGE_WIDTH) # + = too far

        yaw_rate = self._yaw_pid.compute(yaw_error, dt)
        forward_vel = FORWARD_KP * size_error

        # Clamp outputs
        yaw_rate = max(-45.0, min(45.0, yaw_rate))
        forward_vel = max(-2.0, min(3.0, forward_vel))

        logger.debug(
            f"[Follower] yaw_error={yaw_error:.3f} → yaw_rate={yaw_rate:.1f}°/s | "
            f"size_error={size_error:.3f} → fwd={forward_vel:.2f}m/s"
        )

        # Send to drone via MAVSDK (run in background loop)
        self._loop.run_until_complete(
            self._send_offboard_command(yaw_rate, forward_vel)
        )

    async def _send_offboard_command(self, yaw_rate_deg_s: float, forward_mps: float):
        """Send velocity setpoint to PX4 via MAVSDK offboard mode."""
        try:
            if self._drone is None:
                from mavsdk import System
                from mavsdk.offboard import VelocityBodyYawspeed
                self._drone = System()
                px4_host = os.environ.get("PX4_HOST", "0.0.0.0")
                address_mode = os.environ.get("PX4_ADDRESS_MODE", "udp")
                address = f"{address_mode}://{px4_host}:{MAVSDK_PORT}"
                logger.info(f"[Follower] Connecting to PX4 SITL at {address}")
                await self._drone.connect(system_address=address)
                await self._drone.offboard.set_velocity_body(
                    VelocityBodyYawspeed(0.0, 0.0, 0.0, 0.0)
                )
                await self._drone.offboard.start()

            from mavsdk.offboard import VelocityBodyYawspeed
            await self._drone.offboard.set_velocity_body(
                VelocityBodyYawspeed(
                    forward_mps,   # forward velocity m/s
                    0.0,           # lateral velocity m/s
                    0.0,           # vertical velocity m/s (0 = altitude hold)
                    yaw_rate_deg_s,
                )
            )
        except Exception as e:
            logger.error(f"[Follower] MAVSDK error: {e}")


def main():
    if not ROS_AVAILABLE:
        print("[Follower] ROS 2 not sourced. Cannot start.")
        return

    rclpy.init()
    node = FollowerNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
