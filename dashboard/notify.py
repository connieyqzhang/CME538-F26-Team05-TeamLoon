"""
Send text alerts to everyone who signed up on the dashboard.

    python dashboard/notify.py            alerts for TODAY     (run in the morning, e.g. 6:00)
    python dashboard/notify.py tomorrow   alerts for TOMORROW  (run in the evening, e.g. 19:00)

Or double-click dashboard/run_notify.bat. To run it every day automatically, add run_notify.bat to Windows
Task Scheduler. A rider is texted on Medium and High days (risk 0.5+), an operator on High days (0.7+).
Each person gets at most one text per day for each run type. Without Twilio set up (see alerts.py) it only
prints the texts.
"""
import sys

import pandas as pd

import alerts
import live

MESSAGES = {
    "rider": "Leave extra time and check TTC service alerts before you go.",
    "operator": "Stage crews and spare buses, and plan diversions at hotspot stops.",
}

if __name__ == "__main__":
    kind = "tomorrow" if len(sys.argv) > 1 and sys.argv[1].lower().startswith("tom") else "today"
    day = live.today() + pd.Timedelta(days=1 if kind == "tomorrow" else 0)
    subs = alerts.load_subscribers()
    if subs.empty:
        print("No one has signed up for text alerts yet.")
        sys.exit(0)

    bundle, gauges = live.load_bundle(), live.load_gauges()
    low, high = bundle["thresholds"]["rider"], bundle["thresholds"]["ttc_staff"]
    hours = live.predict_days(bundle, gauges, day, day)
    peak_risk, peak_hour = float(hours["risk"].max()), hours["risk"].idxmax()
    level = "High" if peak_risk >= high else "Medium" if peak_risk >= low else "Low"
    print(f"{day:%a %d %b %Y}: {level} risk (peak {peak_risk:.2f} at {peak_hour:%H:00}); {len(subs)} sign-up(s)")

    for s in subs.itertuples():
        alert_at = low if s.view == "rider" else high
        if peak_risk < alert_at:
            continue
        if alerts.already_sent(s.phone, day.date(), kind):
            continue
        when = "today" if kind == "today" else "tomorrow"
        where = f" Your stop: {s.stop_name}." if s.stop_name else ""
        text = (f"TTC weather alert: {level} risk of weather-related bus delays {when} ({day:%a %d %b}), "
                f"worst around {peak_hour:%H:00}. {MESSAGES.get(s.view, MESSAGES['rider'])}{where} "
                f"Reply STOP to unsubscribe.")
        ok, status = alerts.send_sms(s.phone, text)
        print(f"  {alerts.mask(s.phone)} ({s.view}): {status}")
        if ok:
            alerts.record_sent(s.phone, day.date(), kind, text)
