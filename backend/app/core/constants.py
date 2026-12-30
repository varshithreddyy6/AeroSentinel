"""Shared enumeration constants for validation."""

# Valid alert/event severities.
SEVERITIES = frozenset({"critical", "high", "medium", "low", "info"})

# Event categories that the backend can actually generate.
EVENT_CATEGORIES = frozenset(
    {
        "loitering",
        "repeated_vehicle_entry",
        "vehicle_detected",
        "restricted_zone_entry",
        "unusual_time_activity",
        "drone_safety_low_battery",
        "drone_safety_high_altitude",
        "person_detected",
        "unauthorized_entry",
        "perimeter_activity",
        "suspicious_activity",
    }
)
