import json
import os
import smtplib
from email.mime.text import MIMEText

import config


def load_state():
    if os.path.exists(config.STATE_FILE):
        try:
            with open(config.STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_state(state):
    with open(config.STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f)


def send_email(severity, triggered_alerts, market_snapshot):
    subject = f"[{severity}] Cuba Monitor: {', '.join(triggered_alerts.keys()).upper()}"
    body = "\n\n".join([
        f"SEVERITY: {severity} ({len(triggered_alerts)} signal(s) active)",
        market_snapshot,
        "--- TRIGGERED SIGNALS ---",
        *triggered_alerts.values(),
    ])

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