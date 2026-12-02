"""Generate synthetic demo videos and sample images for local demonstration.

The videos are rendered with OpenCV: a faux property scene where a blue truck
rectangle and a skin-toned person figure move across the frame. They are NOT
real drone footage - they exist so that the full video-processing pipeline
(OpenCV extraction -> vision analysis -> indexing -> correlation) can be
exercised with genuine file I/O and genuine (heuristic) image analysis.
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "data" / "demo_videos"
OUT_DIR.mkdir(parents=True, exist_ok=True)

W, H, FPS = 640, 480, 30


def _scene_base(night: bool = False) -> np.ndarray:
    """Faux property scene with a BLUE sky (BGR channels chosen deliberately)."""
    if night:
        top = (90, 40, 20)      # deep blue night sky (B dominant)
        bottom = (100, 75, 55)
        ground_top = (40, 38, 30)
        ground_bot = (20, 18, 15)
    else:
        top = (185, 200, 230)
        bottom = (130, 160, 205)
        ground_top = (90, 85, 70)
        ground_bot = (60, 55, 42)
    img = np.zeros((H, W, 3), dtype=np.uint8)
    for y in range(H):
        t = y / max(H - 1, 1)
        if y < 320:
            img[y, :] = (
                int(top[0] + (bottom[0] - top[0]) * t),
                int(top[1] + (bottom[1] - top[1]) * t),
                int(top[2] + (bottom[2] - top[2]) * t),
            )
        else:
            tg = (y - 320) / max(H - 320 - 1, 1)
            img[y, :] = (
                int(ground_top[0] + (ground_bot[0] - ground_top[0]) * tg),
                int(ground_top[1] + (ground_bot[1] - ground_top[1]) * tg),
                int(ground_top[2] + (ground_bot[2] - ground_top[2]) * tg),
            )
    # property outline
    cv2.rectangle(img, (60, 200), (W - 60, 320), (200, 200, 200), 2)
    # gate marker
    cv2.rectangle(img, (260, 150), (380, 320), (180, 180, 180), 3)
    cv2.putText(img, "MAIN GATE", (252, 140), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.putText(img, "SIMULATED DRONE FEED", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2)
    return img


def _draw_truck(img: np.ndarray, x: int) -> None:
    cv2.rectangle(img, (x, 250), (x + 120, 330), (220, 120, 40), -1)  # blue body
    cv2.rectangle(img, (x + 15, 225), (x + 90, 255), (220, 120, 40), -1)  # cab
    cv2.circle(img, (x + 25, 335), 12, (30, 30, 30), -1)
    cv2.circle(img, (x + 95, 335), 12, (30, 30, 30), -1)


def _draw_person(img: np.ndarray, x: int, y: int) -> None:
    skin = (60, 140, 200)  # BGR-ish skin tone for detection
    cv2.circle(img, (x, y - 60), 12, skin, -1)
    cv2.rectangle(img, (x - 10, y - 50), (x + 10, y), skin, -1)
    cv2.line(img, (x - 10, y - 40), (x - 22, y - 20), skin, 4)
    cv2.line(img, (x + 10, y - 40), (x + 22, y - 20), skin, 4)


def make_yard_video(path: Path, seconds: int = 60) -> None:
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for t in range(seconds * FPS):
        img = _scene_base(night=False)
        if 10 <= t / FPS <= 30:  # truck crosses the yard
            x = 60 + int((t / FPS - 10) * 16)
            _draw_truck(img, x)
        if 40 <= t / FPS <= 55:  # person walks across
            x = 50 + int((t / FPS - 40) * 18)
            _draw_person(img, x, 320)
        vw.write(img)
    vw.release()


def make_night_gate_video(path: Path, seconds: int = 60) -> None:
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for t in range(seconds * FPS):
        img = _scene_base(night=True)
        # person stays near the gate the whole time (loitering pattern)
        x = 300 + int(4 * np.sin(t / 30))
        _draw_person(img, x, 320)
        vw.write(img)
    vw.release()


def make_sample_images(out_dir: Path) -> list[Path]:
    images = []
    for name, night in (("sample_yard_truck.png", False), ("sample_night_person.png", True)):
        img = _scene_base(night=night)
        if "truck" in name:
            _draw_truck(img, 180)
        if "person" in name:
            _draw_person(img, 320, 320)
        p = out_dir / name
        cv2.imwrite(str(p), img)
        images.append(p)
    return images


def main() -> None:
    yard = OUT_DIR / "yard_surveillance.mp4"
    night = OUT_DIR / "gate_night.mp4"
    make_yard_video(yard)
    make_night_gate_video(night)
    imgs = make_sample_images(OUT_DIR)
    print(f"Demo videos written: {yard} ({yard.stat().st_size} bytes), {night} ({night.stat().st_size} bytes)")
    for i in imgs:
        print(f"Sample image written: {i}")


if __name__ == "__main__":
    sys.exit(main())
