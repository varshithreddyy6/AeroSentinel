"""Modular vision analysis for extracted frames.

Providers
---------
``heuristic``  Local OpenCV analysis (default). Real image inference: brightness,
               edge density, dominant colour, and colour-blob detection for
               vehicles / persons. Confidence scores are NOT invented - when the
               provider cannot supply them they are reported as None and the
               result is labelled ``heuristic``.
``gemini``     Google Gemini vision model. Used only when GEMINI_API_KEY is
               configured. Produces captions, scene/activity text and object
               lists with model-provided confidence where available.
``simulated``  Scripted scenario output. Explicitly labelled ``simulated=True``;
               never presented as genuine model output.

The provider is selected via the VISION_PROVIDER environment variable and can
be swapped without changing the rest of the application.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)


class VisionProviderError(RuntimeError):
    """Raised when a vision provider cannot complete analysis."""


@dataclass
class VisionResult:
    caption: str
    scene_description: str
    activity: str
    objects: list[dict] = field(default_factory=list)
    provider: str = "heuristic"
    simulated: bool = False
    confidence_available: bool = False


# --------------------------------------------------------------------------
# Heuristic (local OpenCV) provider
# --------------------------------------------------------------------------
# HSV hue ranges (OpenCV: H in 0-179, S,V in 0-255). Saturation floors keep
# low-saturation backgrounds (e.g. a light-blue sky, which sits near hue 0 at
# low S) from being misclassified as saturated red/blue regions.
_COLOR_RANGES = {
    "blue": ((100, 100, 60), (130, 255, 255)),
    "red": ((0, 100, 60), (8, 255, 255)),
    "red2": ((170, 100, 60), (179, 255, 255)),
    "white": ((0, 0, 180), (179, 60, 255)),
}
_SKIN_RANGE = ((0, 40, 40), (25, 255, 255))


def _color_name(h: int, s: int, v: int) -> str:
    """Map an HSV pixel to a coarse colour name."""
    if v < 60:
        return "dark"
    if s < 40:
        return "white" if v >= 180 else "gray"
    if h < 8 or h >= 170:
        return "red"
    if 95 <= h <= 130:
        return "blue"
    if 20 <= h <= 40:
        return "yellow" if v > 150 else "orange"
    if 40 < h < 95:
        return "green"
    return "other"


def _dominant_color(hsv: np.ndarray) -> str:
    h, s, v = cv2.split(hsv)
    h_flat = h.flatten()
    s_flat = s.flatten()
    v_flat = v.flatten()
    # Quantize hue into 12 bins, weight by saturation*value.
    bins = np.zeros(12, dtype=np.int64)
    weights = np.zeros(12, dtype=np.int64)
    q = (h_flat // 15).astype(np.int64)
    weight = (s_flat * v_flat).astype(np.int64)
    for i in range(12):
        mask = q == i
        bins[i] = np.count_nonzero(mask)
        weights[i] = weight[mask].sum()
    if bins.sum() == 0:
        return "unknown"
    # Prefer colours with meaningful saturation/value, fall back to count.
    idx = int(np.argmax(np.where(weights > 0, weights, bins)))
    mean_s = float(np.mean(s_flat))
    if mean_s < 40:
        return "gray" if float(np.mean(v_flat)) < 180 else "white"
    h_center = idx * 15 + 7
    return _color_name(h_center, 128, 128)


def _largest_blobs(mask: np.ndarray, min_area: int, max_count: int = 3) -> list[dict]:
    mask_u8 = (mask > 0).astype(np.uint8) * 255
    contours, _ = cv2.findContours(mask_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    blobs = []
    for c in contours:
        area = cv2.contourArea(c)
        if area < min_area:
            continue
        x, y, w, h = cv2.boundingRect(c)
        aspect = w / max(h, 1)
        blobs.append({"x": int(x), "y": int(y), "w": int(w), "h": int(h), "area": int(area), "aspect": round(aspect, 2)})
    blobs.sort(key=lambda b: b["area"], reverse=True)
    return blobs[:max_count]


class HeuristicVisionAnalyzer:
    """Local OpenCV-based frame analyzer (no external API required)."""

    provider = "heuristic"

    def analyze(self, image_path: str | Path) -> VisionResult:
        path = Path(image_path)
        img = cv2.imread(str(path))
        if img is None:
            raise VisionProviderError(f"Could not read image: {path}")
        small = cv2.resize(img, (640, 360))
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

        brightness = float(np.mean(gray))
        edges = cv2.Canny(gray, 60, 160)
        edge_density = float(np.count_nonzero(edges)) / edges.size
        dominant = _dominant_color(hsv)

        objects: list[dict] = []
        h, w = small.shape[:2]
        min_area = int(0.004 * w * h)  # ignore speckle

        frame_area = w * h
        for color, (lo, hi) in _COLOR_RANGES.items():
            mask = cv2.inRange(hsv, np.array(lo), np.array(hi))
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            for blob in _largest_blobs(mask, min_area):
                # Wide region -> vehicle-like. Reject region-sized background
                # blobs (e.g. a full-width property outline).
                if blob["aspect"] > 1.3 and blob["area"] < 0.25 * frame_area:
                    objects.append(
                        {
                            "category": "vehicle",
                            "description": f"{color} vehicle",
                            "attributes": {"color": color, "shape": "wide-region"},
                            "confidence": None,  # no model confidence available
                        }
                    )
                    break  # one vehicle estimate per colour

        # Skin-tone, tall blobs -> person candidates.
        skin = cv2.inRange(hsv, np.array(_SKIN_RANGE[0]), np.array(_SKIN_RANGE[1]))
        skin = cv2.morphologyEx(skin, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        for blob in _largest_blobs(skin, int(0.002 * w * h)):
            if 0.4 < blob["aspect"] < 1.0 and blob["h"] > 0.08 * h:
                objects.append(
                    {
                        "category": "person",
                        "description": "person",
                        "attributes": {"activity": "present"},
                        "confidence": None,
                    }
                )
                break

        scene = (
            f"Brightness {brightness:.0f}/255, edge density {edge_density:.3f}, "
            f"dominant colour {dominant}."
        )
        if objects:
            names = sorted({o["description"] for o in objects})
            caption = f"Detected {', '.join(names)} in the frame. {scene}"
            activity = "objects present"
        else:
            caption = f"No prominent objects detected. {scene}"
            activity = "no prominent activity"

        return VisionResult(
            caption=caption,
            scene_description=scene,
            activity=activity,
            objects=objects,
            provider=self.provider,
            simulated=False,
            confidence_available=False,
        )


# --------------------------------------------------------------------------
# Gemini vision provider (optional, API-key driven)
# --------------------------------------------------------------------------
class GeminiVisionAnalyzer:
    """Calls the Gemini generateContent API with an inline image."""

    provider = "gemini"

    def __init__(self) -> None:
        if not settings.gemini_api_key:
            raise VisionProviderError("GEMINI_API_KEY is not configured")

    def analyze(self, image_path: str | Path) -> VisionResult:
        path = Path(image_path)
        img = cv2.imread(str(path))
        if img is None:
            raise VisionProviderError(f"Could not read image: {path}")
        # Downscale to keep request size reasonable.
        img = cv2.resize(img, (1024, 576))
        ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if not ok:
            raise VisionProviderError("Could not encode image for API request")
        b64 = base64.b64encode(buf.tobytes()).decode("ascii")

        prompt = (
            "Describe this drone surveillance frame for a security monitoring "
            "system. Return strict JSON with keys: caption, scene, activity, "
            "objects (list of objects, each with category, description, "
            "attributes dict, confidence float 0-1 or null)."
        )
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": "image/jpeg", "data": b64}},
                    ]
                }
            ],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
        )
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise VisionProviderError(f"Gemini API request failed: {exc}") from exc

        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text)
        except (KeyError, IndexError, ValueError) as exc:
            raise VisionProviderError(f"Unexpected Gemini response: {exc}") from exc

        objects = []
        for o in parsed.get("objects", []):
            objects.append(
                {
                    "category": o.get("category", "unknown"),
                    "description": o.get("description", ""),
                    "attributes": o.get("attributes", {}),
                    "confidence": o.get("confidence"),
                }
            )
        return VisionResult(
            caption=parsed.get("caption", ""),
            scene_description=parsed.get("scene", ""),
            activity=parsed.get("activity", ""),
            objects=objects,
            provider=self.provider,
            simulated=False,
            confidence_available=any(o["confidence"] is not None for o in objects),
        )


# --------------------------------------------------------------------------
# Simulated provider (scenario fixtures)
# --------------------------------------------------------------------------
class SimulatedVisionAnalyzer:
    """Returns scripted, explicitly labelled simulated observations."""

    provider = "simulated"

    def analyze_frame(self, caption: str, objects: list[dict], scene: str = "") -> VisionResult:
        return VisionResult(
            caption=caption,
            scene_description=scene or "Scripted scenario observation.",
            activity="scripted",
            objects=objects,
            provider=self.provider,
            simulated=True,
            confidence_available=False,
        )


def get_vision_analyzer(provider: str | None = None):
    """Factory: return the configured vision analyzer."""
    provider = (provider or settings.vision_provider).lower()
    if provider == "gemini":
        return GeminiVisionAnalyzer()
    if provider == "simulated":
        return SimulatedVisionAnalyzer()
    if provider == "heuristic":
        return HeuristicVisionAnalyzer()
    raise VisionProviderError(f"Unknown vision provider: {provider}")
