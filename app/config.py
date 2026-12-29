"""Configuration for Sparkscrew."""

from __future__ import annotations

import math
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("SPARKSCREW_DATA_DIR", str(BASE_DIR / "data")))
STATIC_DIR = BASE_DIR / "static"

DB_PATH = Path(os.environ.get("SPARKSCREW_DB_PATH", str(DATA_DIR / "sparkscrew.db")))
KEY_FILE_PATH = Path(
    os.environ.get("SPARKSCREW_KEY_FILE", str(DATA_DIR / ".sparkscrew_master_key"))
)

DEFAULT_STUDENT_CAP = int(os.environ.get("SPARKSCREW_STUDENT_CAP", "100"))
WAITLIST_FEE_INR = int(os.environ.get("SPARKSCREW_WAITLIST_FEE_INR", "0"))
SUCCESS_FEE_PERCENT = int(os.environ.get("SPARKSCREW_FEE_PERCENT", "20"))
UPI_ID = os.environ.get("SPARKSCREW_UPI_ID", "").strip()
SESSION_TTL_HOURS = int(os.environ.get("SPARKSCREW_SESSION_TTL_HOURS", "168"))  # 7 days
MAX_ID_PHOTO_BYTES = 2 * 1024 * 1024  # 2 MB
COOKIE_NAME = "sparkscrew_session"
CSRF_HEADER = "x-sparkscrew-csrf"
IS_PRODUCTION = os.environ.get("SPARKSCREW_ENV", "development").lower() == "production"
FORCE_SECURE_COOKIE = os.environ.get("SPARKSCREW_SECURE_COOKIE", "").lower() in {
    "1",
    "true",
    "yes",
} or IS_PRODUCTION

SEED_DEMO_DATA = os.environ.get("SPARKSCREW_SEED_DEMO", "0").lower() in {
    "1",
    "true",
    "yes",
}

ADMIN_EMAIL = os.environ.get("SPARKSCREW_ADMIN_EMAIL", "founder@sparkscrew.in").strip().lower()
ADMIN_PASSWORD = os.environ.get("SPARKSCREW_ADMIN_PASSWORD", "Sparkscrew@Blr2026!")

BANGALORE_AREAS = [
    "Indiranagar",
    "Koramangala",
    "HSR Layout",
    "BTM Layout",
    "Jayanagar",
    "JP Nagar",
    "Malleshwaram",
    "Rajajinagar",
    "Basavanagudi",
    "Banashankari",
    "MG Road / Brigade Rd",
    "Whitefield",
    "Marathahalli",
    "Bellandur",
    "Hebbal",
    "Yelahanka",
    "Electronic City",
    "Kalyan Nagar / HRBR",
    "Frazer Town",
    "RT Nagar",
    "Vijayanagar",
    "Yeshwanthpur",
]

# Approximate center coordinates (lat, lon) for Bengaluru areas (zero Maps API cost!)
AREA_COORDS: dict[str, tuple[float, float]] = {
    "Indiranagar": (12.9784, 77.6408),
    "Koramangala": (12.9352, 77.6245),
    "HSR Layout": (12.9121, 77.6446),
    "BTM Layout": (12.9166, 77.6101),
    "Jayanagar": (12.9308, 77.5838),
    "JP Nagar": (12.9063, 77.5857),
    "Malleshwaram": (13.0031, 77.5643),
    "Rajajinagar": (12.9982, 77.5530),
    "Basavanagudi": (12.9406, 77.5738),
    "Banashankari": (12.9255, 77.5468),
    "MG Road / Brigade Rd": (12.9756, 77.6066),
    "Whitefield": (12.9698, 77.7499),
    "Marathahalli": (12.9591, 77.6974),
    "Bellandur": (12.9259, 77.6762),
    "Hebbal": (13.0358, 77.5970),
    "Yelahanka": (13.1007, 77.5963),
    "Electronic City": (12.8452, 77.6602),
    "Kalyan Nagar / HRBR": (13.0221, 77.6400),
    "Frazer Town": (12.9968, 77.6130),
    "RT Nagar": (13.0213, 77.5964),
    "Vijayanagar": (12.9719, 77.5306),
    "Yeshwanthpur": (13.0285, 77.5409),
}


def estimate_distance_km(from_area: str, to_area: str) -> float | None:
    """Returns estimated road distance in km between two Bengaluru neighborhoods."""
    a = (from_area or "").strip()
    b = (to_area or "").strip()
    if not a or not b:
        return None
    if a.lower() == b.lower():
        return 0.5
    c1 = AREA_COORDS.get(a)
    c2 = AREA_COORDS.get(b)
    if not c1 or not c2:
        return None
    lat1, lon1 = map(math.radians, c1)
    lat2, lon2 = map(math.radians, c2)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    straight_km = 2 * 6371.0 * math.asin(min(1.0, math.sqrt(h)))
    # Approximate city road factor (~1.25x straight-line distance)
    return round(max(0.5, straight_km * 1.25), 1)


def format_distance_label(km: float | None, same_area: bool = False) -> str:
    if km is None:
        return ""
    if same_area or km <= 0.8:
        return "< 1 km away"
    if km == int(km):
        return f"~{int(km)} km away"
    return f"~{km:.1f} km away"

SKILL_SUGGESTIONS = [
    "Billing & POS",
    "Customer Service",
    "Coffee & Cafe",
    "Store Helper",
    "Stock & Inventory",
    "Packing & Dispatch",
    "Tally / Excel",
    "English",
    "Kannada",
    "Hindi",
    "Telugu / Tamil",
    "Social Media / Reels",
    "Event Crew",
    "Pharmacy Assistant",
    "Two-Wheeler License",
    "Photography",
    "Tutoring",
    "Data Entry",
]

ID_TYPES = {
    "masked_aadhaar": "Masked Aadhaar (Last 4 Digits)",
    "college_id": "College Student ID",
    "driving_licence": "Driving Licence",
    "voter_id": "Voter ID (EPIC)",
    "digilocker_ref": "DigiLocker Verification Ref",
}

PAY_TYPES = {
    "hourly": "Hourly",
    "weekly": "Weekly",
    "monthly": "Monthly",
    "student_decides": "Student Decides",
}

JOB_TYPES = {
    "part_time": "Part-time",
    "full_time": "Full-time",
}

APPLICATION_STATUSES = {
    "applied": "Applied",
    "shortlisted": "Shortlisted",
    "interview": "Visit Store / Interview",
    "verified": "ID Verified In-Person",
    "hired": "Hired",
    "declined": "Not Selected",
    "withdrawn": "Withdrawn",
}
