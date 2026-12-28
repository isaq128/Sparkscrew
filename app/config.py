"""Configuration for Sparkscrew."""

from __future__ import annotations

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
