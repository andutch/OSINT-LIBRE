import json
import os
import time
import requests
from obspy import UTCDateTime
from obspy.clients.fdsn import Client
from obspy.signal.trigger import classic_sta_lta

import config


def check_seismic():
    client = Client("EARTHSCOPE")
    end = UTCDateTime.now()
    start = end - 360  # Last 6 minutes
    spikes = []

    for s in config.SEISMIC_STATIONS:
        net, sta, label, thresh = s["net"], s["sta"], s["label"], s["threshold"]
        try:
            st = client.get_waveforms(net, sta, "*", "BHZ,HHZ", start, end)
            st.detrend("demean")
            st.filter("bandpass", freqmin=1.0, freqmax=8.0)

            tr = st[0]
            df = tr.stats.sampling_rate
            cft = classic_sta_lta(tr.data, int(2 * df), int(30 * df))
            max_ratio = float(cft.max())
            print(f"[Seismic] {net}.{sta} ({label}) STA/LTA: {max_ratio:.2f} / {thresh}")

            if max_ratio >= thresh:
                peak_time = tr.stats.starttime + (cft.argmax() / df)
                spikes.append(f"{net}.{sta} ({label}): STA/LTA={max_ratio:.2f} (limit {thresh}) at {peak_time} UTC")
        except Exception as e:
            print(f"[Seismic] {net}.{sta} unavailable/error: {e}")

    if not spikes:
        return None

    # Cross-check USGS across all of Cuba + surrounding waters
    try:
        usgs_url = "https://earthquake.usgs.gov/fdsnws/event/1/query"
        params = {
            "format": "geojson",
            "starttime": (end - 1200).strftime("%Y-%m-%dT%H:%M:%S"),
            "latitude": 21.5,
            "longitude": -79.5,
            "maxradiuskm": 750,
            "minmagnitude": 2.5,
        }
        quakes = requests.get(usgs_url, params=params, timeout=10).json().get("features", [])
        if quakes:
            mag = quakes[0]["properties"].get("mag")
            place = quakes[0]["properties"].get("place")
            print(f"[Seismic] Suppressed {len(spikes)} spike(s): USGS logged M{mag} quake ({place})")
            return None
    except Exception as e:
        print(f"[Seismic] USGS check error: {e}")

    return "SEISMIC SPIKE(S) (No matching USGS quake):\n  - " + "\n  - ".join(spikes)


def check_military_flights():
    try:
        headers = {}
        adsb_key = os.environ.get("ADSBLOL_KEY")
        if adsb_key:
            headers["x-api-key"] = adsb_key

        r = requests.get("https://api.adsb.lol/v2/mil", headers=headers, timeout=15)
        r.raise_for_status()
        aircraft = r.json().get("ac", [])

        in_box, priority_hits = [], []

        for ac in aircraft:
            lat, lon = ac.get("lat"), ac.get("lon")
            if lat is None or lon is None:
                continue
            if config.LAT_MIN <= lat <= config.LAT_MAX and config.LON_MIN <= lon <= config.LON_MAX:
                ac_type = (ac.get("t") or "UNKNOWN").upper()
                callsign = (ac.get("flight") or ac.get("hex") or "N/A").strip()
                desc = f"{callsign} ({ac_type}) @ {lat:.2f},{lon:.2f}"
                in_box.append(desc)
                if ac_type in config.PRIORITY_TYPES:
                    priority_hits.append(desc)

        print(f"[ADS-B] Military aircraft in Cuba box: {len(in_box)} (Priority: {len(priority_hits)})")

        if priority_hits or len(in_box) >= config.MIL_COUNT_THRESHOLD:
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
    lines = []
    try:
        markets = []
        if config.POLYMARKET_SLUGS:
            for slug in config.POLYMARKET_SLUGS:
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