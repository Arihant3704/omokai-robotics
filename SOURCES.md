# Sources and Citations

All external code, architectures, and tools used in this project are listed here with their licenses.

## Flight Stack & Simulation

| Source | URL | License | Usage |
|---|---|---|---|
| PX4 Autopilot | https://github.com/PX4/PX4-Autopilot | BSD-3-Clause | SITL flight stack powering all drone simulations |
| MAVSDK-Python | https://github.com/mavlink/MAVSDK-Python | Apache-2.0 | Python API for mission upload, arming, telemetry, and offboard control |
| jonasvautherin/px4-gazebo-headless | https://hub.docker.com/r/jonasvautherin/px4-gazebo-headless | MIT | PX4 SITL Docker image used in docker-compose.yml |

## NL → Drone Control References

| Source | URL | License | Usage |
|---|---|---|---|
| ChatDrones | https://github.com/Gaurang-1402/ChatDrones | MIT | Architecture reference for NL→JSON→drone pipeline pattern; no code copied directly |
| LLM-controlled-drone | https://github.com/pratikPhadte/LLM-controlled-drone | MIT | Architecture reference for ROS 2 + LLM drone control |
| MAVLink-AI-Agent | https://github.com/SuperMK15/MAVLink-AI-Agent | MIT | Reference for LLM→MAVLink command pattern |

## Vision AI

| Source | URL | License | Usage |
|---|---|---|---|
| Ultralytics YOLOv8 | https://github.com/ultralytics/ultralytics | AGPL-3.0 | Object detection model (yolov8n.pt) used in detector_node.py |
| PX4-ROS2-Gazebo-YOLOv8 | https://github.com/monemati/PX4-ROS2-Gazebo-YOLOv8 | MIT | Architecture reference for drone + ROS 2 + Gazebo + YOLOv8 integration |

## Multi-Agent / Swarm

| Source | URL | License | Usage |
|---|---|---|---|
| PX4_Swarm_Controller | https://github.com/artastier/PX4_Swarm_Controller | MIT | Inspiration for leader-follower formation geometry in formation_manager.py |
| px4_multi_drone_sim | https://github.com/AntonSHBK/px4_multi_drone_sim | MIT | Reference for multi-vehicle Docker Compose launch pattern |

## Navigation & SLAM

| Source | URL | License | Usage |
|---|---|---|---|
| Nav2 | https://github.com/ros-navigation/navigation2 | Apache-2.0 | Autonomous navigation stack for ground robot challenge |
| SLAM Toolbox | https://github.com/SteveMacenski/slam_toolbox | LGPL-2.1 | 2D SLAM for TurtleBot3 navigation challenge |
| TurtleBot3 Simulations | https://github.com/ROBOTIS-GIT/turtlebot3_simulations | Apache-2.0 | Ground robot simulation for SLAM challenge |

## LLM APIs

| Source | URL | License | Usage |
|---|---|---|---|
| Google Generative AI Python SDK | https://github.com/google-gemini/generative-ai-python | Apache-2.0 | Gemini Flash API calls in planner.py |
| OpenAI Python SDK | https://github.com/openai/openai-python | Apache-2.0 | GPT-4o-mini fallback in planner.py |

---

## Note on AI Assistance

AI coding assistants (Antigravity/Claude) were used to accelerate development of boilerplate, documentation, and test scaffolding. All architecture decisions, safety rules, PID tuning values, and system design are the author's own. The author can explain, modify, and debug every function in this codebase.
