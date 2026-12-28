# Cuba OSINT Monitor

An automated, near-real-time open-source intelligence (OSINT) monitor that runs every 5 minutes via GitHub Actions. It watches three independent public telemetry feeds across Cuba, logs live **Polymarket** odds on every run, and sends tiered email alerts to your team when anomalies are detected.

## Project Structure

```text
OSINT-LIBRE/
├── .github/workflows/monitor.yml  # GitHub Actions 5-minute schedule & cache
├── config.py                      # All thresholds, per-station limits, bounding box, slugs
├── sensors.py                     # Seismic, ADS-B, IODA, and Polymarket fetchers
├── notify.py                      # Cooldown state & multi-recipient Gmail delivery
├── monitor.py                     # Entry point orchestrator
└── requirements.txt               # Python dependencies
```

---

## What It Monitors

1. **Multi-Station Seismic Activity (EarthScope FDSN)**
   * Pulls the latest 6 minutes of vertical-axis (`BHZ` / `HHZ`) waveform data across 4 Cuban stations covering East, Central, and West/Havana:
     * **`CU.GTBY`** — Guantanamo Bay (East)
     * **`CW.SOR`** — Soroa, Artemisa (West Havana / Mariel)
     * **`CW.CAMR`** — Camariocas, Matanzas (East Havana / Matanzas)
     * **`CW.MGV`** — Manicaragua, Villa Clara (Central Cuba)
   * Applies a `1–8 Hz` bandpass filter and computes a Short-Term Average / Long-Term Average (**STA/LTA**) ratio against each station's individual threshold in `config.py`.
   * **Earthquake Filter:** Cross-checks the **USGS Earthquake API** (750 km radius over the last 20 minutes) to suppress alerts caused by routine Caribbean earthquakes.

2. **Military Aircraft Activity (`adsb.lol`)**
   * Queries the live global military ADS-B feed and filters for aircraft inside a bounding box covering Cuba, the Florida Straits, and the Windward Passage (`19.0°–25.0° N`, `-85.5° to -73.5° W`).
   * Triggers an alert if total military aircraft in the zone reach `MIL_COUNT_THRESHOLD` or if any priority strike-support/reconnaissance airframes are detected (`KC-135`, `KC-46`, `KC-10`, `E-3`, `RC-135`, `P-8`, bombers, or fighters).

3. **Cuban Internet Outages (Georgia Tech IODA)**
   * Polls the IODA v2 Outage Alerts API for country code `CU` over the last 15 minutes.
   * Triggers an alert on any `warning` or `critical` nationwide connectivity drop (BGP or active probing).

4. **Live Polymarket Odds (Gamma API)**
   * Queries Polymarket's public Gamma API on every run and prints the current `YES` price and 24-hour volume of active Cuba markets in the Actions log and at the top of any alert email.

---

## Alerting Features

* **Severity Tiers (`[WATCH]` vs. `[CRITICAL]`):**
  * **`[WATCH]`:** A single sensor triggered.
  * **`[CRITICAL]`:** Two or more independent sensors triggered simultaneously (correlated event).
* **45-Minute Alert Cooldown:** Uses GitHub Actions Cache (`alert_state.json`) to suppress duplicate `[WATCH]` emails for the same sensor for 45 minutes. **`[CRITICAL]` escalations always bypass the cooldown.**
* **Multi-Recipient Email:** Sends alerts to multiple team members via a single comma-separated `EMAIL_TO` secret.

---

## Setup (Fork & Deploy for Free)

GitHub Actions runs free with unlimited minutes on **Public** repositories. All credentials stay encrypted in **GitHub Secrets** and are never committed to code.

### 1. Fork or Clone This Repo
Keep the repository visibility set to **Public** (private repos on the free tier will exhaust monthly compute limits when running every 5 minutes).

### 2. Add GitHub Secrets
Go to **Settings → Secrets and variables → Actions → New repository secret** and add:

| Secret Name | Description | Required? |
| :--- | :--- | :--- |
| `EMAIL_USER` | Your Gmail address (e.g., `you@gmail.com`) | Yes |
| `EMAIL_PASS` | 16-character [Gmail App Password](https://myaccount.google.com/apppasswords) (requires 2FA) | Yes |
| `EMAIL_TO` | Comma-separated recipient email(s) (e.g., `a@gmail.com, b@gmail.com`) | Yes |
| `ADSBLOL_KEY` | Free adhoc API key from [adsb.lol/mmb](https://adsb.lol/mmb) to avoid shared-IP rate limits | Optional |

### 3. Enable & Test the Workflow
1. Go to the **Actions** tab and enable workflows if prompted.
2. Select **Cuba OSINT Monitor** → click **Run workflow** to trigger a manual test.
3. Open the run logs under **Run monitor script** to verify all 4 seismic stations, ADS-B, IODA, and Polymarket odds return clean readings.

---

## Tuning Thresholds

All tunable settings live in **`config.py`**—no need to edit sensor or alerting logic:

* `SEISMIC_STATIONS`: Adjust each station's individual `threshold` based on its baseline STA/LTA readings in the logs (or add/remove stations).
* `MIL_COUNT_THRESHOLD` (default `4`): Minimum number of military aircraft in the bounding box to trigger a general alert.
* `COOLDOWN_MINUTES` (default `45`): Minutes to suppress repeat `[WATCH]` alerts for the same sensor.
* `LAT_MIN / LAT_MAX / LON_MIN / LON_MAX`: Tighten `LAT_MAX` (e.g., from `25.0` to `23.8`) to exclude routine training flights near Key West / South Florida.
* `PRIORITY_TYPES`: Add or remove ICAO aircraft type codes.
* `POLYMARKET_SLUGS`: Optionally add exact Polymarket event slugs (from the market URL) to pin specific contracts instead of auto-scanning by keyword.

---

## Turning It Off & Limitations

* **Disable Monitoring:** Go to **Actions → Cuba OSINT Monitor → `...` (top right) → Disable workflow**.
* **GitHub Actions Cron Delay:** Scheduled workflows run approximately every 5 minutes, though GitHub may delay or drop runs during peak load.
* **60-Day Inactivity Pause:** GitHub automatically disables scheduled workflows if a public repository has no commits for 60 days.
* **`CW` Station Uptime:** Cuban national network (`CW`) stations rely on local power and telecoms and may occasionally drop out or run noisier than `CU.GTBY`; unavailable stations are logged and skipped without crashing the run.