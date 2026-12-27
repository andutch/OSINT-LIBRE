# Cuba OSINT Monitor

An automated, near-real-time open-source intelligence (OSINT) monitor that runs every 5 minutes via GitHub Actions. It watches three independent public telemetry feeds around Cuba and sends instant alerts via **Email (Gmail SMTP)** and/or **ntfy.sh** push notifications when anomalies are detected.

## What It Monitors

1. **Seismic Activity (`CU.GTBY` — Guantanamo Bay)**
   * Pulls the latest 6 minutes of vertical-axis (`BHZ`) waveform data from the EarthScope/IRIS FDSN network.
   * Applies a `1–8 Hz` bandpass filter and computes a Short-Term Average / Long-Term Average (**STA/LTA**) ratio to detect sudden high-frequency energy spikes.
   * **Earthquake Filter:** Automatically cross-checks the **USGS Earthquake API** (within 600 km over the last 20 minutes) to suppress alerts caused by routine Caribbean earthquakes.

2. **Military Aircraft Activity (`adsb.lol`)**
   * Queries the live global military ADS-B feed and filters for aircraft inside a bounding box covering Cuba, the Florida Straits, and the Windward Passage (`19.0°–25.0° N`, `-85.5° to -73.5° W`).
   * Triggers an alert if total military aircraft in the zone reach the configured threshold or if any priority strike-support/reconnaissance airframes are detected (e.g., `KC-135`, `KC-46`, `E-3`, `RC-135`, `P-8`, bombers, or fighters).

3. **Cuban Internet Outages (Georgia Tech IODA)**
   * Polls the IODA v2 Outage Alerts API for country code `CU` over the last 15 minutes.
   * Triggers an alert on any `warning` or `critical` nationwide connectivity drop (BGP or active probing).

---

## Setup (Fork & Deploy for Free)

GitHub Actions runs free with unlimited minutes on **Public** repositories. All credentials stay encrypted in **GitHub Secrets** and are never committed to code.

### 1. Fork or Clone This Repo
Make sure your repository visibility is set to **Public** (private repos on the free tier will exhaust monthly compute limits when running every 5 minutes).

### 2. Add GitHub Secrets
Go to your repo's **Settings → Secrets and variables → Actions → New repository secret** and add:

| Secret Name | Description | Required? |
| :--- | :--- | :--- |
| `EMAIL_USER` | Your Gmail address (e.g., `you@gmail.com`) | Yes (for email) |
| `EMAIL_PASS` | 16-character [Gmail App Password](https://myaccount.google.com/apppasswords) (requires 2FA) | Yes (for email) |
| `EMAIL_TO` | Recipient email address for alerts | Yes (for email) |
| `NTFY_TOPIC` | Random, hard-to-guess topic name for instant phone push via [ntfy.sh](https://ntfy.sh) | Optional |
| `ADSBLOL_KEY` | Free adhoc API key from [adsb.lol/mmb](https://www.adsb.lol/mmb) to avoid shared-IP rate limits | Optional |

### 3. Enable & Test the Workflow
1. Go to the **Actions** tab and enable workflows if prompted.
2. Select **Cuba OSINT Monitor** → click **Run workflow** to trigger a manual test.
3. Open the run logs under **Run monitor script** to verify all three feeds return clean readings.

---

## Tuning Thresholds

All tunable parameters live at the top of `monitor.py`:

* `SEISMIC_STA_LTA_THRESHOLD` (default `4.5`): Raise to `5.5–6.0` if ocean microseisms or local noise trigger false alarms.
* `MIL_COUNT_THRESHOLD` (default `4`): Minimum number of military aircraft in the bounding box to trigger a general alert.
* `LAT_MIN / LAT_MAX / LON_MIN / LON_MAX`: Tighten `LAT_MAX` (e.g., from `25.0` to `23.8`) to exclude routine training flights near Key West / South Florida.
* `PRIORITY_TYPES`: Add or remove ICAO aircraft type codes (e.g., remove `"P8"` if routine maritime patrols cause noise).

---

## Limitations & Notes

* **GitHub Actions Cron Delay:** Scheduled workflows run approximately every 5 minutes, though GitHub may delay runs by 5–15 minutes during peak load.
* **60-Day Inactivity Pause:** GitHub automatically disables scheduled workflows if a public repository has no commits for 60 days. Make a minor commit or click **Enable workflow** in the Actions tab periodically to keep it running.
* **Seismic Range:** Station `CU.GTBY` is on the eastern tip of Cuba and primarily detects nearby events; smaller conventional blasts far to the west (e.g., near Havana) may not register above background noise.