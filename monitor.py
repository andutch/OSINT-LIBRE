import os
import time
import smtplib
import requests
from email.mime.text import MIMEText
from obspy import UTCDateTime
from obspy.clients.fdsn import Client
from obspy.signal.trigger import classic_sta_lta

# --- TUNABLE THRESHOLDS ---
SEISMIC_STA_LTA_THRESHOLD = 0.1
MIL_COUNT_THRESHOLD = 4  # Alert if this many military aircraft enter the box
# Bounding box: Cuba + Florida Straits + Windward Passage
LAT_MIN, LAT_MAX = 19.0, 25.0
LON_MIN, LON_MAX = -85.5, -73.5
PRIORITY_TYPES = {
    "K35R", "KC46", "KC10", "E3TF", "E3CF", "R135",
    "P8", "B52", "B1", "B2", "F15", "F16", "F18", "F22", "F35"
}


def check_seismic():
    alerts = []
    try:
        client = Client("IRIS")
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
            # Cross-check USGS to filter out natural earthquakes in last 20 mins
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
                alerts.append(
                    f"SEISMIC SPIKE (CU.GTBY): STA/LTA={max_ratio:.2f} at {peak_time} UTC "
                    f"(No matching USGS earthquake logged)"
                )
    except Exception as e:
        print(f"[Seismic] Error: {e}")
    return alerts


def check_military_flights():
    alerts = []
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
            alerts.append(
                f"MILITARY AIRCRAFT ACTIVITY ({len(in_box)} total, {len(priority_hits)} priority):\n  - {summary}"
            )
    except Exception as e:
        print(f"[ADS-B] Error: {e}")
    return alerts


def check_cuba_internet():
    alerts = []
    try:
        now = int(time.time())
        url = "https://api.ioda.inetintel.cc.gatech.edu/v2/outages/alerts"
        params = {
            "entityType": "country",
            "entityCode": "CU",
            "from": now - 900,  # Last 15 minutes
            "until": now,
        }
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        data = r.json().get("data", [])
        active = [a for a in data if a.get("level") in ("critical", "warning")]
        print(f"[IODA] Cuba internet alerts (last 15m): {len(active)}")

        if active:
            sources = ", ".join({a.get("datasource", "unknown") for a in active})
            alerts.append(
                f"CUBA INTERNET OUTAGE ALERT (IODA): {len(active)} alert(s) triggered via {sources}"
            )
    except Exception as e:
        print(f"[IODA] Error: {e}")
    return alerts


def send_notifications(alerts):
    body = "AUTOMATED OSINT ALERT — CUBA MONITOR\n\n" + "\n\n".join(alerts)
    subject = f"ALERT: {len(alerts)} Cuba Monitor Signal(s) Triggered"

# 1. Email via Gmail SMTP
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
        print(f"[Notify] Email sent to {len(recipients)} recipient(s).")

    # 2. Optional instant phone push via ntfy.sh
    ntfy_topic = os.environ.get("NTFY_TOPIC")
    if ntfy_topic:
        requests.post(
            f"https://ntfy.sh/{ntfy_topic}",
            data=body.encode("utf-8"),
            headers={"Title": subject, "Priority": "urgent"},
            timeout=10,
        )
        print("[Notify] ntfy push sent.")


def main():
    alerts = []
    alerts.extend(check_seismic())
    alerts.extend(check_military_flights())
    alerts.extend(check_cuba_internet())

    if alerts:
        send_notifications(alerts)
    else:
        print("All clear — no alerts triggered.")


if __name__ == "__main__":
    main()