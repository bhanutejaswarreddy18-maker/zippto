"""Central configuration and constants for Zippto Night Owl Analytics."""

from __future__ import annotations

import json
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
SQL_DIR = PROJECT_ROOT / "sql"
REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

DB_PATH = DATA_PROCESSED_DIR / "zippto_night_owl.db"

# Analytical period boundaries (all in IST, naive timestamps representing Asia/Kolkata)
START_DATE_IST = pd.Timestamp("2026-08-03 00:00:00")
LAUNCH_DATE_IST = pd.Timestamp("2026-09-28 00:00:00")
END_DATE_INCLUSIVE_IST = pd.Timestamp("2026-11-22 23:59:59")
POST_LAUNCH_START_DATE = "2026-09-28"
POST_LAUNCH_END_DATE = "2026-11-22"  # 56 nights (weeks 9-16)

# Night definition: 00:00 to 04:00 IST (hours 0, 1, 2, 3)
NIGHT_HOURS = (0, 1, 2, 3)

# Standardized city spellings mapping (lowercased, stripped -> canonical name)
CITY_MAPPING = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

CANONICAL_CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]


def load_cost_sheet() -> dict:
    """Load cost parameters from cost_sheet.json."""
    path = DATA_RAW_DIR / "cost_sheet.json"
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_rider_cost_by_hour() -> pd.DataFrame:
    """Load hourly rider cost table from cost_rider_by_hour.csv."""
    return pd.read_csv(DATA_RAW_DIR / "cost_rider_by_hour.csv")


def assign_hour_band(hour: int) -> str:
    """Map an IST hour (0-23) to a business hour band."""
    if 0 <= hour <= 3:
        return "00-04 Night"
    if 4 <= hour <= 5:
        return "04-06 Closed"
    if 6 <= hour <= 10:
        return "06-11 Morning"
    if 11 <= hour <= 15:
        return "11-16 Afternoon"
    if 16 <= hour <= 20:
        return "16-21 Evening"
    return "21-24 Late Night"


HOUR_BAND_ORDER = [
    "00-04 Night",
    "06-11 Morning",
    "11-16 Afternoon",
    "16-21 Evening",
    "21-24 Late Night",
]
