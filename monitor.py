import json
import os
import smtplib
import time
from email.mime.text import MIMEText
import requests
from obspy import UTCDateTime
from obspy.clients.fdsn import Client
from obspy.signal.trigger import classic_sta_lta

# --- TUNABLE THRESHOLDS ---
SEISMIC_STA_LTA_THRESHOLD = 5.0
MIL_COUNT_THRESHOLD = 4
COOLDOWN_MINUTES = 45
STATE_FILE = "alert_state.json"

# Bounding box: Cuba + Florida Straits + Windward Passage
LAT_MIN, LAT_MAX = 19.0, 25.0
LON_MIN, LON_MAX = -85.5, -73.5
PRIORITY_TYPES = {
    "K35R", "KC46", "KC10", "E3TF", "E3CF", "R135",
    "P8", "B52", "B1", "B2", "F15", "F16", "F18", "F22", "F35"
}

# Optional: add exact Polymarket event slugs (from the URL) if you want specific markets tracked
POLYMARKET_SLUGS = []


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f)


def check_seismic():
    try:
        client = Client("EARTHSCOPE")
        end = UTCDateTime.now()
        start = end - 360  # Last 6 minutes
        st = client.get_waveforms("CU", "GTBY", "00", "BHZ", start, end)
        st.detrend("demean")
        st.filter("bandpass", freqmin=1.0, freqmax=8.0)

        tr = st[0]
        df = tr.stats.sampling_rate
        cft = classic_sta_lta(tr.data, int(2 * df), int(30 * df))
        max_ratio = float(cft.max())
        print(f"[Seismic] GTBY max STA/LTA: {max_ratio:.2f}")

        if max_ratio >= SEISMIC_STA_LTA_THRESHOLD:
            usgs_url = "https://earthquake.usgs.gov/fdsnws/event/1/query"
            params = {
                "format": "geojson",
                "starttime": (end - 1200).strftime("%Y-%m-%dT%H:%M:%S"),
                "latitude": 19.9,
                "longitude": -75.1,
                "maxradiuskm": 600,
                "minmagnitude": 2.5,
            }
            r = requests.get(usgs_url, params=params, timeout=10).json()
            quakes = r.get("features", [])
            if quakes:
                mag = quakes[0]["properties"].get("mag")
                place = quakes[0]["properties"].get("place")
                print(f"[Seismic] Suppressed: USGS logged M{mag} quake ({place})")
            else:
                peak_time = tr.stats.starttime + (cft.argmax() / df)
                return (
                    f"SEISMIC SPIKE (CU.GTBY): STA/LTA={max_ratio:.2f} at {peak_time} UTC "
                    f"(No matching USGS earthquake logged)"
                )
    except Exception as e:
        print(f"[Seismic] Error: {e}")
    return None


def check_military_flights():
    try:
        headers = {}
        adsb_key = os.environ.get("ADSBLOL_KEY")
        if adsb_key:
            headers["x-api-key"] = adsb_key

        r = requests.get("https://api.adsb.lol/v2/mil", headers=headers, timeout=15)
        r.raise_for_status()
        aircraft = r.json().get("ac", [])

        in_box = []
        priority_hits = []

        for ac in aircraft:
            lat, lon = ac.get("lat"), ac.get("lon")
            if lat is None or lon is None:
                continue
            if LAT_MIN <= lat <= LAT_MAX and LON_MIN <= lon <= LON_MAX:
                ac_type = (ac.get("t") or "UNKNOWN").upper()
                callsign = (ac.get("flight") or ac.get("hex") or "N/A").strip()
                desc = f"{callsign} ({ac_type}) @ {lat:.2f},{lon:.2f}"
                in_box.append(desc)
                if ac_type in PRIORITY_TYPES:
                    priority_hits.append(desc)

        print(f"[ADS-B] Military aircraft in Cuba box: {len(in_box)} (Priority: {len(priority_hits)})")

        if priority_hits or len(in_box) >= MIL_COUNT_THRESHOLD:
            summary = "\n  - ".join(in_box[:10])
            return (
                f"MILITARY AIRCRAFT ACTIVITY ({len(in_box)} total, {len(priority_hits)} priority):\n"
                f"  - {summary}"
            )
    except Exception as e:
        print(f"[ADS-B] Error: {e}")
    return None


def check_cuba_internet():
    try:
        now = int(time.time())
        url = "https://api.ioda.inetintel.cc.gatech.edu/v2/outages/alerts"
        params = {
            "entityType": "country",
            "entityCode": "CU",
            "from": now - 900,
            "until": now,
        }
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        data = r.json().get("data", [])
        active = [a for a in data if a.get("level") in ("critical", "warning")]
        print(f"[IODA] Cuba internet alerts (last 15m): {len(active)}")

        if active:
            sources = ", ".join({a.get("datasource", "unknown") for a in active})
            return f"CUBA INTERNET OUTAGE ALERT (IODA): {len(active)} alert(s) triggered via {sources}"
    except Exception as e:
        print(f"[IODA] Error: {e}")
    return None


def get_polymarket_odds():
    """Fetch live Yes odds for active Cuba markets from Polymarket's public Gamma API."""
    lines = []
    try:
        markets = []
        if POLYMARKET_SLUGS:
            for slug in POLYMARKET_SLUGS:
                r = requests.get(
                    "https://gamma-api.polymarket.com/events",
                    params={"slug": slug},
                    timeout=10,
                )
                for ev in r.json():
                    markets.extend(ev.get("markets", []))
        else:
            r = requests.get(
                "https://gamma-api.polymarket.com/markets",
                params={"closed": "false", "limit": 100, "order": "volume24hr", "ascending": "false"},
                timeout=10,
            )
            for m in r.json():
                q = (m.get("question") or "").lower()
                if "cuba" in q and any(k in q for k in ("strike", "military", "invade", "attack", "us ", "u.s.")):
                    markets.append(m)

        for m in markets[:5]:
            question = m.get("question", "Unknown market")
            raw_prices = m.get("outcomePrices", "[]")
            prices = json.loads(raw_prices) if isinstance(raw_prices, str) else raw_prices
            yes_pct = f"{float(prices[0]) * 100:.1f}%" if prices else "N/A"
            vol = float(m.get("volume24hr") or 0)
            lines.append(f"  - {question}: YES {yes_pct} (24h vol: ${vol:,.0f})")
    except Exception as e:
        print(f"[Polymarket] Error: {e}")

    if lines:
        return "LIVE POLYMARKET ODDS:\n" + "\n".join(lines)
    return "LIVE POLYMARKET ODDS: No matching active Cuba strike markets found."


def send_notifications(severity, triggered_alerts, market_snapshot):
    subject = f"[{severity}] Cuba Monitor: {', '.join(triggered_alerts.keys()).upper()}"
    body_parts = [
        f"SEVERITY: {severity} ({len(triggered_alerts)} signal(s) active)",
        market_snapshot,
        "--- TRIGGERED SIGNALS ---",
        *triggered_alerts.values(),
    ]
    body = "\n\n".join(body_parts)

    user = os.environ.get("EMAIL_USER")
    password = os.environ.get("EMAIL_PASS")
    recipients_raw = os.environ.get("EMAIL_TO", "")
    recipients = [e.strip() for e in recipients_raw.split(",") if e.strip()]

    if user and password and recipients:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = user
        msg["To"] = ", ".join(recipients)
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(user, password)
            server.sendmail(user, recipients, msg.as_string())
        print(f"[Notify] {severity} email sent to {len(recipients)} recipient(s).")


def main():
    state = load_state()
    now = time.time()
    cooldown_sec = COOLDOWN_MINUTES * 60

    checks = {
        "seismic": check_seismic(),
        "adsb": check_military_flights(),
        "ioda": check_cuba_internet(),
    }
    market_snapshot = get_polymarket_odds()
    print(f"[Polymarket]\n{market_snapshot}")

    active = {k: v for k, v in checks.items() if v is not None}

    if not active:
        print("All clear — no alerts triggered.")
        return

    severity = "CRITICAL" if len(active) >= 2 else "WATCH"

    # Suppress duplicate WATCH alerts inside cooldown, but NEVER suppress a CRITICAL escalation
    if severity == "CRITICAL":
        to_send = active
    else:
        to_send = {
            k: v for k, v in active.items()
            if (now - state.get(k, 0)) >= cooldown_sec
        }

    if not to_send:
        print(f"[Cooldown] Suppressed repeat alert(s) for {list(active.keys())} (within {COOLDOWN_MINUTES}m).")
        return

    send_notifications(severity, to_send, market_snapshot)

    for k in to_send:
        state[k] = now
    save_state(state)


if __name__ == "__main__":
    main()