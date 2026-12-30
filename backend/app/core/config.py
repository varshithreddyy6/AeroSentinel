"""Application configuration loaded from environment variables.

All settings have safe local-development defaults. Secrets (API keys) are
never hardcoded; they are read from the environment only.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend/
PROJECT_ROOT = BASE_DIR.parent                              # repo root

DATA_DIR = Path(os.getenv("DATA_DIR", PROJECT_ROOT / "data"))
VIDEO_DIR = DATA_DIR / "videos"
FRAME_DIR = DATA_DIR / "frames"
DEMO_SCENARIO_DIR = DATA_DIR / "demo_scenarios"
DB_DIR = DATA_DIR / "database"

for _d in (DATA_DIR, VIDEO_DIR, FRAME_DIR, DEMO_SCENARIO_DIR, DB_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# M12: single source of truth for the simulation disclaimer (used by the
# health endpoint, monitoring status and the frontend).
SIMULATION_LABEL = "SIMULATED TELEMETRY — not physical drone data"


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    """Runtime settings for the Drone Security Analyst backend."""

    # --- Filesystem ---------------------------------------------------
    data_dir: Path = DATA_DIR
    video_dir: Path = VIDEO_DIR
    frame_dir: Path = FRAME_DIR
    demo_scenario_dir: Path = DEMO_SCENARIO_DIR

    # --- Database ------------------------------------------------------
    database_url: str = os.getenv(
        "DATABASE_URL", f"sqlite:///{DB_DIR / 'drone_security.db'}"
    )

    # --- Auth ----------------------------------------------------------
    # NOTE: the default secret is for LOCAL DEMO ONLY. Set SECRET_KEY in
    # production. Tokens are signed with itsdangerous timed serializer.
    secret_key: str = os.getenv("SECRET_KEY", "dev-only-local-secret-change-me")
    token_max_age_seconds: int = int(os.getenv("TOKEN_MAX_AGE_SECONDS", 60 * 60 * 24 * 7))
    pbkdf2_iterations: int = int(os.getenv("PBKDF2_ITERATIONS", 260_000))
    # Production mode: when ENVIRONMENT=production (or RENDER=true), the
    # default SECRET_KEY is rejected at startup so tokens can't be forged.
    environment: str = os.getenv("ENVIRONMENT", "development")
    _DEFAULT_SECRET = "dev-only-local-secret-change-me"

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() in {"production", "prod"} or _env_bool(
            "RENDER", False
        )

    @property
    def secret_key_is_safe(self) -> bool:
        """True when the secret is set and not the insecure local default."""
        return (
            not self.is_production
            or (bool(self.secret_key) and self.secret_key != self._DEFAULT_SECRET)
        )

    # --- Vision provider -----------------------------------------------
    # "heuristic"  -> local OpenCV analysis (default, offline, real inference)
    # "gemini"     -> Gemini vision API (requires GEMINI_API_KEY)
    # "simulated"  -> scenario-scripted descriptions (explicitly labelled)
    vision_provider: str = os.getenv("VISION_PROVIDER", "heuristic")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

    # --- Agent LLM (optional; deterministic planner used when absent) --
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")

    # --- Video processing ----------------------------------------------
    # Default frame sampling strategy: one frame every N seconds. This keeps
    # vision cost and latency bounded for long recordings.
    default_sample_interval_seconds: float = float(
        os.getenv("DEFAULT_SAMPLE_INTERVAL_SECONDS", 2.0)
    )
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", 200))
    allowed_video_extensions = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
    allowed_image_extensions = {".jpg", ".jpeg", ".png", ".webp"}

    # --- Monitoring simulation -----------------------------------------
    simulation_interval_seconds: float = float(
        os.getenv("SIMULATION_INTERVAL_SECONDS", 1.0)
    )

    @property
    def simulation_label(self) -> str:
        return SIMULATION_LABEL

    # --- Security rules (configurable) ----------------------------------
    loitering_threshold_seconds: int = int(os.getenv("LOITERING_THRESHOLD_SECONDS", 120))
    repeated_vehicle_window_minutes: int = int(os.getenv("REPEATED_VEHICLE_WINDOW_MINUTES", 30))
    restricted_zones: str = os.getenv(
        "RESTRICTED_ZONES", "garage,warehouse,server_room"
    )
    # High-risk activity window: 22:00 - 06:00 (configurable as HH:MM-HH:MM).
    # This window is expressed in the *property's local time*, so the rule is
    # evaluated against the local clock, not UTC (F-03 fix).
    high_risk_window: str = os.getenv("HIGH_RISK_WINDOW", "22:00-06:00")
    # IANA timezone of the monitored property. The high-risk window and any
    # time-of-day rule are evaluated in this zone. Defaults to Hyderabad.
    property_timezone: str = os.getenv("PROPERTY_TIMEZONE", "Asia/Kolkata")
    max_drone_altitude_m: float = float(os.getenv("MAX_DRONE_ALTITUDE_M", 120.0))
    low_battery_threshold_pct: float = float(os.getenv("LOW_BATTERY_THRESHOLD_PCT", 20.0))

    # --- CORS ----------------------------------------------------------
    cors_origins: str = os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    )

    @property
    def restricted_zone_set(self) -> set[str]:
        return {z.strip().lower() for z in self.restricted_zones.split(",") if z.strip()}

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
