"""
Keeps a record of the live TTC feed, so past days can be compared with what the model predicted.

    python dashboard/live_logger.py          (or double-click dashboard/run_logger.bat)

Every 5 minutes it reads the TTC GTFS-Realtime trip updates and bus alerts and appends one line to
data/live/weather_realtime_log.csv (weather-related alerts, the routes they affect, and how late the buses on those
routes are) and the weather-related alerts themselves to data/live/weather_alerts_log.csv. Delays without a weather
alert are not recorded. The dashboard draws these as the "actual" line for each day.
Stop it with Ctrl+C.
"""
import time

import pandas as pd

import ttc_realtime as rt

EVERY_SECONDS = 300

if __name__ == "__main__":
    print("Logging the live TTC feed every", EVERY_SECONDS // 60, "minutes to", rt.LIVE_DIR)
    while True:
        try:
            trips, feed_time = rt.trip_delays()
            alerts = rt.bus_alerts()
            snap = rt.weather_snapshot(trips, alerts, feed_time)
            rt.log_snapshot(snap, alerts)
            late = "n/a" if snap["share_late_5min"] is None else f"{snap['share_late_5min']:.0%}"
            print(f"{snap['time']:%Y-%m-%d %H:%M}  weather alerts {snap['weather_alerts']}  "
                  f"routes [{snap['weather_routes']}]  buses on them 5+ min late {late}")
        except Exception as e:
            print(pd.Timestamp.now().strftime("%H:%M"), "feed not reachable:", e)
        time.sleep(EVERY_SECONDS)
