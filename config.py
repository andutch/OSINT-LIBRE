# --- GENERAL ---
COOLDOWN_MINUTES = 45
STATE_FILE = "alert_state.json"

# --- SEISMIC (Per-station STA/LTA thresholds) ---
SEISMIC_STATIONS = [
    {"net": "CU", "sta": "GTBY", "label": "Guantanamo Bay (East)",   "threshold": 6.0},
    {"net": "CW", "sta": "SOR",  "label": "Soroa / West Havana",     "threshold": 5.5},
    {"net": "CW", "sta": "CAMR", "label": "Matanzas / East Havana",  "threshold": 6.0},
    {"net": "CW", "sta": "MGV",  "label": "Villa Clara (Central)",   "threshold": 5.5},
]

# --- MILITARY ADS-B ---
MIL_COUNT_THRESHOLD = 4
LAT_MIN, LAT_MAX = 19.0, 25.0
LON_MIN, LON_MAX = -85.5, -73.5
PRIORITY_TYPES = {
    "K35R", "KC46", "KC10", "E3TF", "E3CF", "R135",
    "P8", "B52", "B1", "B2", "F15", "F16", "F18", "F22", "F35",
}

# --- POLYMARKET ---
# Optional: add exact event slugs from Polymarket URLs to pin specific markets
POLYMARKET_SLUGS = []