"""
Omokai LLM Planner
Converts a natural-language operator prompt into a candidate mission JSON
by calling the Gemini API (or OpenAI / local Ollama as fallback).

The LLM NEVER controls the vehicle. It only proposes a JSON plan.
"""

from __future__ import annotations

import json
import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# System prompt — defines the JSON contract for the LLM
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """
You are a drone mission planner AI for Omokai Robotics.
Your ONLY job is to interpret a natural-language operator command and output a
valid mission JSON object. You NEVER fly the drone yourself.

## JSON Schema Reference (omokai-mission-v1)
{
  "schema_version": "omokai-mission-v1",
  "vehicle_id": "<string, e.g. drone_1>",
  "description": "<short human-readable summary>",
  "repeat": <int, 1-10>,
  "default_altitude_m": <float, 2-120>,
  "default_speed_mps": <float, 0.5-15>,
  "waypoints": [
    {"lat": <float>, "lon": <float>, "alt_m": <float, 2-120>, "action": "fly_to"}
  ],
  "return_to_home": <bool>,
  "track_target": <null or COCO class string e.g. "person">,
  "follow_on_detect": <bool>,
  "detection_confidence_threshold": <float 0.1-1.0>,
  "formation": <null | "wedge" | "line" | "diamond" | "column">,
  "agents": [],
  "navigate_to_pose": null,
  "constraints": {
    "max_altitude_m": 120,
    "max_speed_mps": 15,
    "geofence_polygon": []
  }
}

## Simulation Home Location (use as reference point for waypoints)
Home: lat=47.3977419, lon=8.5455935, alt=488m MSL

## Rules
1. Output ONLY a valid JSON object. No prose, no markdown fences.
2. Altitude must be 2-120 m. Speed must be 0.5-15 m/s.
3. For a patrol loop, repeat the waypoints array and set "repeat" accordingly.
4. For multi-agent: populate the "agents" array with per-agent objects.
5. For vision/tracking: set "track_target" to the COCO class name.
6. If unclear, choose safe defaults (15 m altitude, 5 m/s speed).
"""


def _call_gemini(prompt: str, model: str = "gemini-1.5-flash") -> str:
    """Call Google Gemini API and return raw text response."""
    try:
        import google.generativeai as genai
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise EnvironmentError("GEMINI_API_KEY not set")
        genai.configure(api_key=api_key)
        gen_model = genai.GenerativeModel(
            model_name=model,
            generation_config={"response_mime_type": "application/json"},
        )
        response = gen_model.generate_content(
            f"{SYSTEM_PROMPT}\n\nOperator command: {prompt}"
        )
        return response.text
    except ImportError:
        raise ImportError("google-generativeai not installed. Run: pip install google-generativeai")


def _call_openai(prompt: str, model: str = "gpt-4o-mini") -> str:
    """Call OpenAI API and return raw text response."""
    try:
        from openai import OpenAI
        client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
        response = client.chat.completions.create(
            model=model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Operator command: {prompt}"},
            ],
        )
        return response.choices[0].message.content
    except ImportError:
        raise ImportError("openai not installed. Run: pip install openai")


def _call_ollama(prompt: str, model: str = "llama3") -> str:
    """Call local Ollama API and return raw text response."""
    import urllib.request
    payload = json.dumps({
        "model": model,
        "prompt": f"{SYSTEM_PROMPT}\n\nOperator command: {prompt}\n\nOutput ONLY the JSON object:",
        "stream": False,
        "format": "json",
    }).encode()
    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read())
        return data["response"]


def _mock_planner(prompt: str) -> dict:
    """Mock planner for offline/local testing and demos."""
    prompt_lower = prompt.lower()
    if "patrol" in prompt_lower or "perimeter" in prompt_lower or "loop" in prompt_lower:
        return {
            "schema_version": "omokai-mission-v1",
            "vehicle_id": "drone_1",
            "description": "Patrol perimeter twice at 15m (Mock)",
            "repeat": 2,
            "default_altitude_m": 15.0,
            "default_speed_mps": 5.0,
            "waypoints": [
                {"lat": 47.3977419, "lon": 8.5455935, "alt_m": 15.0, "action": "fly_to"},
                {"lat": 47.3980, "lon": 8.5460, "alt_m": 15.0, "action": "fly_to"},
                {"lat": 47.3977, "lon": 8.5450, "alt_m": 15.0, "action": "fly_to"},
            ],
            "return_to_home": True,
        }
    elif "follow" in prompt_lower or "track" in prompt_lower or "person" in prompt_lower:
        return {
            "schema_version": "omokai-mission-v1",
            "vehicle_id": "drone_1",
            "description": "Find and follow person (Mock)",
            "repeat": 1,
            "default_altitude_m": 20.0,
            "default_speed_mps": 3.0,
            "waypoints": [
                {"lat": 47.3977419, "lon": 8.5455935, "alt_m": 20.0, "action": "fly_to"},
            ],
            "track_target": "person",
            "follow_on_detect": True,
        }
    elif "wedge" in prompt_lower or "formation" in prompt_lower or "three" in prompt_lower:
        return {
            "schema_version": "omokai-mission-v1",
            "vehicle_id": "drone_1",
            "description": "Three drones in wedge (Mock)",
            "formation": "wedge",
            "agents": [
                {"vehicle_id": "drone_1", "role": "leader", "waypoints": []},
                {"vehicle_id": "drone_2", "role": "follower", "waypoints": []},
                {"vehicle_id": "drone_3", "role": "follower", "waypoints": []},
            ],
            "waypoints": [
                {"lat": 47.3977419, "lon": 8.5455935, "alt_m": 15.0, "action": "fly_to"},
                {"lat": 47.3980, "lon": 8.5460, "alt_m": 15.0, "action": "fly_to"},
            ],
            "return_to_home": True,
        }
    elif "navigate" in prompt_lower or "pose" in prompt_lower or "slam" in prompt_lower:
        return {
            "schema_version": "omokai-mission-v1",
            "vehicle_id": "turtlebot_1",
            "description": "Navigate autonomously topose (Mock)",
            "repeat": 1,
            "default_altitude_m": 2.0,
            "default_speed_mps": 0.5,
            "waypoints": [],
            "navigate_to_pose": {"x": 3.0, "y": -1.5, "frame": "map"},
        }
    else:
        # Generic fallback
        return {
            "schema_version": "omokai-mission-v1",
            "vehicle_id": "drone_1",
            "description": "Default safe waypoint mission (Mock)",
            "repeat": 1,
            "default_altitude_m": 15.0,
            "default_speed_mps": 5.0,
            "waypoints": [
                {"lat": 47.3977419, "lon": 8.5455935, "alt_m": 15.0, "action": "fly_to"},
            ],
            "return_to_home": True,
        }


def generate_mission_json(
    prompt: str,
    provider: str = "gemini",
    max_retries: int = 3,
) -> dict:
    """
    Convert a natural-language prompt to a raw mission JSON dict.
    Tries the specified LLM provider, retries on parse errors.

    Args:
        prompt: Operator natural-language command.
        provider: 'gemini' | 'openai' | 'ollama' | 'mock'
        max_retries: Number of LLM retry attempts.

    Returns:
        dict: Raw mission JSON (NOT yet validated by Pydantic).
    """
    if provider == "mock":
        logger.info(f"[Planner] Using mock provider for prompt: {prompt}")
        return _mock_planner(prompt)

    last_error: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            logger.info(f"[Planner] Attempt {attempt}/{max_retries} via {provider}")
            if provider == "gemini":
                raw = _call_gemini(prompt)
            elif provider == "openai":
                raw = _call_openai(prompt)
            elif provider == "ollama":
                raw = _call_ollama(prompt)
            else:
                raise ValueError(f"Unknown provider: {provider}")

            parsed = json.loads(raw)
            logger.info("[Planner] ✅ LLM returned valid JSON")
            return parsed

        except json.JSONDecodeError as e:
            logger.warning(f"[Planner] JSON parse error on attempt {attempt}: {e}")
            last_error = e
        except Exception as e:
            logger.warning(f"[Planner] Error on attempt {attempt}: {e}")
            last_error = e

    raise RuntimeError(f"Planner failed after {max_retries} attempts. Last error: {last_error}")

