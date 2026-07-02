# Architecture — Omokai Robotics Drone System

## Design Philosophy

> The LLM proposes. The validator gates. The executor acts. The LLM never touches MAVLink.

This separation is not just good practice — it is the fundamental safety property that makes the system auditable. A human (or automated check) can inspect the validated JSON before the drone ever moves.

---

## Stage 1: LLM Planner (`planner.py`)

**Input:** Natural-language operator command  
**Output:** Raw JSON dict (unvalidated)

The planner wraps any LLM provider (Gemini Flash, GPT-4o-mini, Ollama/Llama3) behind a uniform interface. The system prompt defines the exact JSON schema the LLM must produce, with all field names, types, and constraints described explicitly.

**Key implementation details:**
- Uses `response_mime_type="application/json"` (Gemini) or `response_format={"type":"json_object"}` (OpenAI) to force structured output
- Retries up to 3× on JSON parse errors before raising
- The system prompt references the simulation home coordinates so the LLM generates plausible waypoints

**What the LLM cannot do:**
- Issue MAVLink commands directly
- Exceed schema-defined field bounds (these are enforced downstream)
- Determine whether its plan is safe (that is the validator's job)

---

## Stage 2: Validator (`validator.py`)

**Input:** Raw dict from planner  
**Output:** `ValidationResult(ok, mission: MissionV1, errors: list[str])`

Two layers of validation:

1. **Pydantic schema validation** — type safety, field presence, range constraints
2. **Hard safety rules** — altitude ceiling, speed limit, registered vehicle whitelist, semantic checks (e.g. `follow_on_detect` requires `track_target`)

If validation fails, the CLI retries the planner (up to 3×) with the error message appended to the prompt. If all retries fail, execution is aborted — the drone never moves.

The validated `MissionV1` object is saved to `./logs/{mission_id}_validated.json` for audit.

---

## Stage 3: Deterministic Executor (`executor.py`)

**Input:** Validated `MissionV1`  
**Output:** MAVLink commands via MAVSDK-Python

The executor is a pure function of its input: `f(MissionV1) → flight`. Same JSON always produces the same behaviour. The LLM is never called again.

**Flight sequence:**
1. Connect to PX4 SITL via UDP
2. Wait for GPS lock
3. Build MAVSDK `MissionPlan` from waypoints × repeat
4. Upload mission → Arm → Takeoff → Execute mission → Land/RTH
5. Append structured JSON log lines for every event

**For ground robot (Nav2 path):**
- Executor calls the `NavigateToPose` ROS 2 action server instead of MAVSDK
- The robot plans its own collision-free path using Nav2 + SLAM Toolbox

---

## Challenge 1: Multi-Agent Formations

The squad JSON contains a top-level `agents` array (one entry per vehicle) and a `formation` enum. The Formation Manager computes per-agent GPS waypoints by offsetting the leader path in NED coordinates.

```
Leader path (GPS) → Formation Manager → Agent 1 waypoints (GPS)
                                      → Agent 2 waypoints (GPS offset by dx, dy)
                                      → Agent 3 waypoints (GPS offset by dx, dy)
```

Each agent runs its own executor instance in a separate Python thread, communicating independently with its PX4 SITL instance on a separate UDP port (14540, 14541, 14542).

**Formation geometries** (`formation_manager.py`):
- `wedge`: [0,0], [-5m, +3m], [-5m, -3m]
- `line`: [0,0], [-5m, 0], [-10m, 0]
- `diamond`: [0,0], [-4m, +4m], [-4m, -4m], [-8m, 0]
- `column`: [0,0], [0, -5m], [0, -10m]

---

## Challenge 2: SLAM / Autonomous Navigation

**Implementation:** TurtleBot3 Burger + SLAM Toolbox + Nav2

The LLM emits `"navigate_to_pose": {"x": 3.0, "y": -1.5, "frame": "map"}` instead of raw waypoints. The executor calls the Nav2 `NavigateToPose` action server, which:
1. Plans a collision-free path using the current SLAM map
2. Executes the path with obstacle avoidance
3. Updates the map continuously as new sensor data arrives

This means the robot can navigate to goals in partially unknown environments — it discovers and avoids obstacles that were not present in the initial map.

---

## Challenge 3: Vision AI — Target Detection + Follow

**Pipeline:**
```
Gazebo camera plugin → /drone_1/camera/image_raw (ROS 2)
                          ↓
                    detector_node.py  (YOLOv8n ONNX, every 5th frame)
                          ↓ (on target detection)
                    Snapshot saved → /detection_alerts published
                          ↓
                    follower_node.py (PID yaw + forward velocity)
                          ↓
                    MAVSDK offboard velocity commands → PX4 SITL
```

**PID follower control:**
- Yaw error = `(bbox_center_x - image_width/2) / image_width` ∈ [-0.5, 0.5]
- Yaw rate = Kp × error (P-only for yaw)
- Forward velocity = Kp × (target_bbox_size - current_bbox_size)
- Altitude: constant (offboard `VelocityBodyYawspeed` with vertical_mps=0)

**Target class is configurable** via mission JSON `track_target` field (any COCO class name).

---

## Web UI (`web_ui.py`)

An optional thin Flask interface sits in front of the same pipeline as the CLI.

```
Browser → POST /api/mission
            │  { prompt, provider, dry_run, multi }
            ▼
       web_ui.py
            │  calls generate_mission_json() → validate_mission() → execute_mission()
            │  (exact same functions as cli.py)
            ▼
       JSON response → rendered in browser
```

**Endpoints:**
| Endpoint | Method | Description |
|---|---|---|
| `/` | GET | Dark-mode dashboard HTML |
| `/api/mission` | POST | Submit a mission; returns validation result + mission summary |
| `/api/missions` | GET | List all submitted missions (in-process history) |
| `/api/health` | GET | Healthcheck |

**Run:**
```bash
pip install flask
python mission_control/web_ui.py   # → http://localhost:5000
# Or:
make web
```

---

## Scaling to Real-World Deployment

| Demo Limitation | Real-World Solution |
|---|---|
| GPS waypoints hardcoded in simulation | RTK-GPS + GCS geofence upload; MAVLink `MISSION_ITEM_INT` |
| Single LLM call | Agentic loop: retry on failure, re-plan on obstacle, track mission state |
| YOLO on CPU (5 fps) | TensorRT + INT8 on Jetson Orin NX @ 150+ FPS |
| Formation: no inter-agent collision | ORCA velocity obstacles or DJI Enterprise swarm firmware |
| SLAM Toolbox 2D | RTAB-Map 3D + IMU + GNSS fusion for outdoor GPS-denied |
| LLM hallucination risk | Validator retries + human-in-the-loop approval for high-risk missions |
| Local Docker | K3s edge cluster on ground station + OTA mission push |
| Single geofence | Hierarchical zones: no-fly, caution, operational |
