"""Ask Grok for a body-fat range from two photos. Never invent a number."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL = "grok-4.7"

PROMPT = """You estimate adult body-fat percentage from two photos of the same person: a front view and a side view.
Use sex, age, height, and weight only as context. Do not compute body fat from a formula alone.
Return a range in percentage points, not a false-precision tenth. The span from low to high must be at least 2 points.
If the photo is cropped, baggy, poorly lit, a mirror selfie that hides the torso, or not a clear adult person, widen the range and say so. If you cannot see a person, set confidence to "low", use a very wide range, and explain that in limitations.
Respond with JSON only, no markdown, in this shape:
{"low": number, "high": number, "midpoint": number, "confidence": "low"|"medium"|"high", "cues": [string], "limitations": [string]}
low and high must be between 3 and 60. midpoint is the center of your range.
"""


class EstimateError(Exception):
    pass


def load_api_key() -> str:
    key = os.environ.get("XAI_API_KEY", "").strip()
    if key:
        return key
    env_path = ROOT / ".env"
    if env_path.is_file():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            if name.strip() == "XAI_API_KEY":
                value = value.strip().strip('"').strip("'")
                if value:
                    os.environ["XAI_API_KEY"] = value
                    return value
    raise EstimateError(
        "Missing XAI_API_KEY. Add it to the environment or to a .env file in this folder."
    )


def parse_estimate(text: str) -> dict | None:
    if not text:
        return None
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.S)
    if fence:
        cleaned = fence.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            cleaned = cleaned[start : end + 1]
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    return data


def validate(data: dict) -> str | None:
    try:
        low = float(data["low"])
        high = float(data["high"])
        midpoint = float(data["midpoint"])
    except (KeyError, TypeError, ValueError):
        return "Estimate is missing numeric low, high, or midpoint."
    confidence = data.get("confidence")
    if confidence not in ("low", "medium", "high"):
        return "Confidence must be low, medium, or high."
    if not (3 <= low <= 60 and 3 <= high <= 60):
        return "Range must stay between 3 and 60."
    if high < low:
        return "High is below low."
    if high - low < 2:
        return "Range is narrower than 2 points."
    if not (low <= midpoint <= high):
        return "Midpoint sits outside the range."
    cues = data.get("cues")
    limitations = data.get("limitations")
    if not isinstance(cues, list) or not isinstance(limitations, list):
        return "Cues and limitations must be lists."
    if not all(isinstance(item, str) and item.strip() for item in cues + limitations):
        return "Cues and limitations must be non-empty strings."
    return None


def normalize(data: dict) -> dict:
    return {
        "low": round(float(data["low"]), 1),
        "high": round(float(data["high"]), 1),
        "midpoint": round(float(data["midpoint"]), 1),
        "confidence": data["confidence"],
        "cues": [item.strip() for item in data["cues"]][:8],
        "limitations": [item.strip() for item in data["limitations"]][:8],
    }


def _output_text(response) -> str:
    text = getattr(response, "output_text", None)
    if isinstance(text, str) and text.strip():
        return text
    parts: list[str] = []
    for item in getattr(response, "output", []) or []:
        for block in getattr(item, "content", []) or []:
            chunk = getattr(block, "text", None)
            if chunk:
                parts.append(chunk)
    return "\n".join(parts)


def _profile_text(profile: dict) -> str:
    feet = int(profile["height_in"] // 12)
    inches = round(profile["height_in"] - feet * 12, 1)
    return (
        f"Sex: {profile['sex']}. Age: {profile['age']}. "
        f"Height: {feet} ft {inches} in ({profile['height_in']:.1f} in). "
        f"Weight: {profile['weight_lb']:.1f} lb."
    )


def estimate(front_data_url: str, side_data_url: str, profile: dict) -> dict:
    key = load_api_key()
    from openai import OpenAI
    import httpx

    client = OpenAI(
        api_key=key,
        base_url="https://api.x.ai/v1",
        timeout=httpx.Timeout(120.0),
    )
    user_text = PROMPT + "\n" + _profile_text(profile)
    content = [
        {"type": "input_text", "text": user_text},
        {"type": "input_image", "image_url": front_data_url, "detail": "high"},
        {"type": "input_text", "text": "Front view."},
        {"type": "input_image", "image_url": side_data_url, "detail": "high"},
        {"type": "input_text", "text": "Side view."},
    ]
    last_error = "The model did not return a usable estimate."
    for attempt in range(2):
        response = client.responses.create(
            model=MODEL,
            input=[{"role": "user", "content": content}],
        )
        parsed = parse_estimate(_output_text(response))
        if parsed is None:
            last_error = "The model did not return JSON."
            content = [
                {
                    "type": "input_text",
                    "text": user_text
                    + "\nYour previous reply was not valid JSON. Reply with the JSON object only.",
                },
                {"type": "input_image", "image_url": front_data_url, "detail": "high"},
                {"type": "input_image", "image_url": side_data_url, "detail": "high"},
            ]
            continue
        problem = validate(parsed)
        if problem:
            last_error = problem
            content = [
                {
                    "type": "input_text",
                    "text": user_text
                    + f"\nYour previous JSON was rejected: {problem} Reply with corrected JSON only.",
                },
                {"type": "input_image", "image_url": front_data_url, "detail": "high"},
                {"type": "input_image", "image_url": side_data_url, "detail": "high"},
            ]
            continue
        return normalize(parsed)
    raise EstimateError(last_error)
