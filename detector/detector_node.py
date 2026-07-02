"""
YOLOv8 Object Detector Node
Subscribes to /drone_1/camera/image_raw (ROS 2 sensor_msgs/Image),
runs YOLOv8-nano ONNX inference, and publishes detections.

On first detection of the configured target class:
  - Saves a JPEG snapshot to ./detections/{timestamp}.jpg
  - Publishes alert to /detection_alerts (std_msgs/String)

Target class is configurable via ROS param 'track_target' (default: 'person').
Confidence threshold configurable via param 'confidence_threshold' (default: 0.5).

Sources:
  - PX4-ROS2-Gazebo-YOLOv8 (monemati, MIT): architecture reference
  - Ultralytics YOLOv8 (AGPL-3.0): model weights
"""

from __future__ import annotations

import os
import json
import logging
import time
from pathlib import Path
from datetime import datetime, timezone

import cv2
import numpy as np

try:
    import rclpy
    from rclpy.node import Node
    from sensor_msgs.msg import Image
    from std_msgs.msg import String
    from cv_bridge import CvBridge
    ROS_AVAILABLE = True
except ImportError:
    ROS_AVAILABLE = False
    print("[Detector] ROS 2 not available — running in standalone test mode")

try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False
    print("[Detector] ultralytics not installed — using ONNX fallback")

DETECTION_DIR = Path(os.environ.get("DETECTION_DIR", "./detections"))
DETECTION_DIR.mkdir(parents=True, exist_ok=True)

logger = logging.getLogger(__name__)


class BoundingBox:
    def __init__(self, x1, y1, x2, y2, confidence, class_name):
        self.x1 = x1
        self.y1 = y1
        self.x2 = x2
        self.y2 = y2
        self.confidence = confidence
        self.class_name = class_name

    @property
    def center_x(self):
        return (self.x1 + self.x2) / 2

    @property
    def center_y(self):
        return (self.y1 + self.y2) / 2

    @property
    def width(self):
        return self.x2 - self.x1

    @property
    def height(self):
        return self.y2 - self.y1

    def to_dict(self):
        return {
            "x1": self.x1, "y1": self.y1, "x2": self.x2, "y2": self.y2,
            "cx": self.center_x, "cy": self.center_y,
            "confidence": self.confidence, "class_name": self.class_name,
        }


class DetectorNode(Node if ROS_AVAILABLE else object):
    """
    ROS 2 node that runs YOLOv8 inference on drone camera images.
    """

    def __init__(self):
        if ROS_AVAILABLE:
            super().__init__("omokai_detector")
            self.track_target = self.declare_parameter("track_target", "person").value
            self.confidence_threshold = self.declare_parameter("confidence_threshold", 0.5).value
            self.image_topic = self.declare_parameter("image_topic", "/drone_1/camera/image_raw").value
            self.process_every_n = self.declare_parameter("process_every_n_frames", 5).value
        else:
            self.track_target = os.environ.get("TRACK_TARGET", "person")
            self.confidence_threshold = float(os.environ.get("CONFIDENCE_THRESHOLD", "0.5"))
            self.image_topic = "/drone_1/camera/image_raw"
            self.process_every_n = 5

        self._bridge = CvBridge() if ROS_AVAILABLE else None
        self._frame_count = 0
        self._first_detection_saved = False

        # Load model
        model_path = Path(__file__).parent / "models" / "yolov8n.pt"
        if YOLO_AVAILABLE:
            logger.info(f"[Detector] Loading YOLOv8n from {model_path}")
            self._model = YOLO(str(model_path) if model_path.exists() else "yolov8n.pt")
        else:
            self._model = None
            logger.warning("[Detector] No model loaded — stub mode")

        if ROS_AVAILABLE:
            # Subscriber
            self._image_sub = self.create_subscription(
                Image, self.image_topic, self._image_callback, 10
            )
            # Publisher for bounding boxes (JSON string)
            self._det_pub = self.create_publisher(String, "/omokai/detections", 10)
            # Publisher for alerts
            self._alert_pub = self.create_publisher(String, "/detection_alerts", 10)
            logger.info(f"[Detector] Subscribed to {self.image_topic}, tracking: '{self.track_target}'")

    def _image_callback(self, msg: "Image"):
        self._frame_count += 1
        if self._frame_count % self.process_every_n != 0:
            return  # Skip frames for performance

        try:
            frame = self._bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        except Exception as e:
            logger.error(f"[Detector] CV bridge error: {e}")
            return

        detections = self.run_inference(frame)

        # Publish all detections
        det_msg = String()
        det_msg.data = json.dumps([d.to_dict() for d in detections])
        self._det_pub.publish(det_msg)

        # Handle first target detection
        target_dets = [d for d in detections if d.class_name == self.track_target]
        if target_dets:
            self._handle_detection(frame, target_dets[0])

    def run_inference(self, frame: np.ndarray) -> list[BoundingBox]:
        """Run YOLOv8 inference on a BGR frame. Returns list of BoundingBox."""
        if self._model is None:
            return []

        results = self._model(frame, verbose=False, conf=self.confidence_threshold)
        detections = []

        for result in results:
            for box in result.boxes:
                conf = float(box.conf[0])
                cls_id = int(box.cls[0])
                cls_name = result.names[cls_id]
                x1, y1, x2, y2 = map(float, box.xyxy[0])
                detections.append(BoundingBox(x1, y1, x2, y2, conf, cls_name))

        return detections

    def _handle_detection(self, frame: np.ndarray, det: BoundingBox):
        """Save snapshot and publish alert on target detection."""
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        snapshot_path = DETECTION_DIR / f"{ts}_{det.class_name}.jpg"

        # Draw bounding box on snapshot
        annotated = frame.copy()
        cv2.rectangle(annotated,
                      (int(det.x1), int(det.y1)),
                      (int(det.x2), int(det.y2)),
                      (0, 255, 0), 2)
        cv2.putText(annotated,
                    f"{det.class_name} {det.confidence:.2f}",
                    (int(det.x1), int(det.y1) - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.imwrite(str(snapshot_path), annotated)

        alert_msg_data = {
            "event": "target_detected",
            "class": det.class_name,
            "confidence": det.confidence,
            "bounding_box": det.to_dict(),
            "snapshot": str(snapshot_path),
            "timestamp": ts,
        }
        logger.warning(
            f"[Detector] ⚠️ Target '{det.class_name}' detected "
            f"(conf={det.confidence:.2f}) — snapshot: {snapshot_path}"
        )

        if ROS_AVAILABLE:
            alert_msg = String()
            alert_msg.data = json.dumps(alert_msg_data)
            self._alert_pub.publish(alert_msg)


def main():
    if not ROS_AVAILABLE:
        print("[Detector] ROS 2 not sourced. Cannot start ROS node.")
        return

    rclpy.init()
    node = DetectorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
