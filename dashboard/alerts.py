"""
Text-message alerts: sign-ups from the dashboard, and sending the texts (dashboard/notify.py).

Sign-ups are kept on this computer only, in data/alerts/subscribers.csv. That folder has its own .gitignore,
so phone numbers are never committed to GitHub.

Texts are sent through Twilio (https://www.twilio.com), a paid SMS service. Set three environment variables:
    TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN   (from the Twilio console)
    TWILIO_FROM                             (your Twilio phone number, e.g. +14165550123)
Without them, notify.py runs as a test and only prints the texts it would send.
"""
import os
import re
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
ALERT_DIR = ROOT / "data" / "alerts"
SUBSCRIBERS = ALERT_DIR / "subscribers.csv"
SENT_LOG = ALERT_DIR / "sent_log.csv"
COLUMNS = ["phone", "view", "stop_id", "stop_name", "signed_up"]


def _ensure_dir():
    ALERT_DIR.mkdir(parents=True, exist_ok=True)
    ignore = ALERT_DIR / ".gitignore"
    if not ignore.exists():
        ignore.write_text("# phone numbers stay on this computer\n*\n!.gitignore\n")


def normalize_phone(text):
    """Canadian / US numbers to +1XXXXXXXXXX. Returns None if it isn't a valid 10-digit number."""
    digits = re.sub(r"\D", "", str(text))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] in "01" or digits[3] in "01":
        return None
    return "+1" + digits


def mask(phone):
    return f"(•••) •••-{phone[-4:]}"


def load_subscribers():
    if not SUBSCRIBERS.exists():
        return pd.DataFrame(columns=COLUMNS)
    return pd.read_csv(SUBSCRIBERS, dtype=str).fillna("")


def subscribe(phone, view, stop_id="", stop_name=""):
    """Add or update a sign-up (one per phone number)."""
    _ensure_dir()
    subs = load_subscribers()
    subs = subs[subs["phone"] != phone]
    row = {"phone": phone, "view": view, "stop_id": str(stop_id or ""), "stop_name": stop_name or "",
           "signed_up": pd.Timestamp.now(tz="America/Toronto").strftime("%Y-%m-%d %H:%M")}
    pd.concat([subs, pd.DataFrame([row])], ignore_index=True)[COLUMNS].to_csv(SUBSCRIBERS, index=False)


def unsubscribe(phone):
    subs = load_subscribers()
    if phone not in set(subs["phone"]):
        return False
    _ensure_dir()
    subs[subs["phone"] != phone].to_csv(SUBSCRIBERS, index=False)
    return True


def already_sent(phone, day, kind):
    if not SENT_LOG.exists():
        return False
    log = pd.read_csv(SENT_LOG, dtype=str)
    return bool(((log["phone"] == phone) & (log["day"] == str(day)) & (log["kind"] == kind)).any())


def record_sent(phone, day, kind, text):
    _ensure_dir()
    row = pd.DataFrame([{"phone": phone, "day": str(day), "kind": kind, "text": text,
                         "sent": pd.Timestamp.now(tz="America/Toronto").strftime("%Y-%m-%d %H:%M")}])
    row.to_csv(SENT_LOG, mode="a", header=not SENT_LOG.exists(), index=False)


def send_sms(to, text):
    """Send one text with Twilio. Returns (sent, message). Without Twilio settings it only prints (test mode)."""
    sid, token, sender = (os.environ.get(k) for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"))
    if not (sid and token and sender):
        print(f"[test mode, not sent] to {mask(to)}: {text}")
        return False, "test mode (Twilio not set up)"
    r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                      data={"To": to, "From": sender, "Body": text}, auth=(sid, token), timeout=30)
    ok = r.status_code in (200, 201)
    return ok, "sent" if ok else f"Twilio error {r.status_code}: {r.text[:200]}"
