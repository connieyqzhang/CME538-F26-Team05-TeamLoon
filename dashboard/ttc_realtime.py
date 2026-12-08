"""
TTC delays: live (GTFS-Realtime) and recorded (Toronto Open Data).

Live feeds (no API key):
    https://gtfsrt.ttc.ca/trips/update?format=binary   trip updates: how late each bus is at its next stops
    https://gtfsrt.ttc.ca/alerts/bus?format=binary     service alerts for bus routes (detours, delays, ...)
Recorded delays:
    Toronto Open Data "ttc-bus-delay-data" (monthly updates). Weather delays have code MFWEA.

Only WEATHER delays are used. Trip updates say how late each bus is but not why, so live delays are counted only
for buses on routes that have an active weather-related service alert (cause WEATHER, or wording about snow, ice,
freezing rain, flooding or storms). Recorded delays use the TTC's weather code MFWEA.

Live data has no history, so every fetch is appended to data/live/ so the dashboard can draw today's curve.
"""
import re
import time
from io import BytesIO
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
LIVE_DIR = ROOT / "data" / "live"
TZ = "America/Toronto"

TRIPS_URLS = ["https://gtfsrt.ttc.ca/trips/update?format=binary", "https://bustime.ttc.ca/gtfsrt/trips"]
ALERTS_URLS = ["https://gtfsrt.ttc.ca/alerts/bus?format=binary", "https://bustime.ttc.ca/gtfsrt/alerts"]
CKAN = "https://ckan0.cf.opendata.inter.prod-toronto.ca"

WEATHER_CAUSE = 8          # GTFS-Realtime Alert.Cause.WEATHER
WEATHER_WORDS = re.compile(r"\b(weather|snow\w*|ice|icy|freezing|flood\w*|storm\w*|slippery|blizzard|"
                           r"winter conditions|road conditions|hail|wind ?storm)\b", re.I)


# ---------------------------------------------------------------- live feeds
def _fetch_feed(urls, timeout=20):
    from google.transit import gtfs_realtime_pb2     # pip install gtfs-realtime-bindings

    last = None
    for url in urls:
        try:
            r = requests.get(url, timeout=timeout)
            r.raise_for_status()
            feed = gtfs_realtime_pb2.FeedMessage()
            feed.ParseFromString(r.content)
            return feed
        except Exception as e:       # try the next mirror
            last = e
    raise ConnectionError(f"TTC real-time feed not reachable ({last})")


def _local(ts):
    return pd.to_datetime(ts, unit="s", utc=True).tz_convert(TZ).tz_localize(None) if ts else pd.NaT


def _text(ts):
    """First translation of a GTFS-RT TranslatedString."""
    return ts.translation[0].text if len(ts.translation) else ""


def trip_delays(feed=None, routes=None):
    """One row per (bus trip, upcoming stop): route, stop, predicted time and delay in minutes.
    With `routes`, only buses on those routes are decoded (much faster)."""
    feed = feed or _fetch_feed(TRIPS_URLS)
    rows = []
    for e in feed.entity:
        if not e.HasField("trip_update"):
            continue
        tu = e.trip_update
        if routes is not None and tu.trip.route_id not in routes:
            continue
        trip_delay = tu.delay if tu.HasField("delay") else None
        for stu in tu.stop_time_update:
            ev = stu.arrival if stu.HasField("arrival") else stu.departure
            delay = ev.delay if ev.HasField("delay") else trip_delay
            rows.append({"trip_id": tu.trip.trip_id, "route_id": tu.trip.route_id, "vehicle": tu.vehicle.id,
                         "stop_id": stu.stop_id, "stop_sequence": stu.stop_sequence,
                         "time": _local(ev.time) if ev.HasField("time") else pd.NaT,
                         "delay_min": None if delay is None else delay / 60})
    df = pd.DataFrame(rows, columns=["trip_id", "route_id", "vehicle", "stop_id", "stop_sequence", "time", "delay_min"])
    df["delay_min"] = pd.to_numeric(df["delay_min"])
    return df, _local(feed.header.timestamp)


def bus_alerts(feed=None):
    """Active bus service alerts, flagged as weather-related by cause or wording."""
    feed = feed or _fetch_feed(ALERTS_URLS)
    now = time.time()
    rows = []
    for e in feed.entity:
        if not e.HasField("alert"):
            continue
        a = e.alert
        active = (not len(a.active_period)) or any(
            (p.start or 0) <= now and (not p.end or p.end >= now) for p in a.active_period)
        if not active:
            continue
        header, desc = _text(a.header_text), _text(a.description_text)
        rows.append({"id": e.id,
                     "routes": ", ".join(sorted({i.route_id for i in a.informed_entity if i.route_id})),
                     "header": header, "description": desc,
                     "weather": a.cause == WEATHER_CAUSE or bool(WEATHER_WORDS.search(header + " " + desc))})
    return pd.DataFrame(rows, columns=["id", "routes", "header", "description", "weather"])


def weather_routes(alerts):
    """Routes named in active weather-related alerts."""
    w = alerts[alerts["weather"]] if len(alerts) else alerts
    routes = set()
    for r in w.get("routes", []):
        routes |= {x.strip() for x in str(r).split(",") if x.strip()}
    return routes


def weather_snapshot(trips, alerts, feed_time):
    """
    Weather delays on the network at one moment: how many weather-related alerts are active, which routes they
    affect, and how late the buses on those routes are. Buses on other routes are left out (no weather cause).
    """
    routes = weather_routes(alerts)
    nxt = trips.sort_values("stop_sequence").drop_duplicates("trip_id")      # each bus at its next stop
    on = nxt[nxt["route_id"].astype(str).isin(routes)]
    d = on["delay_min"].dropna()
    return {"time": (feed_time if pd.notna(feed_time) else pd.Timestamp.now(tz=TZ).tz_localize(None)).floor("s"),
            "weather_alerts": int(alerts["weather"].sum()) if len(alerts) else 0,
            "weather_routes": ", ".join(sorted(routes, key=lambda x: (len(x), x))),
            "buses_on_weather_routes": int(on["trip_id"].nunique()),
            "median_delay_min": float(d.median()) if d.size else None,
            "share_late_5min": float((d >= 5).mean()) if d.size else None}


def stop_arrivals(trips, stop_id, routes, n=8):
    """Next buses at one stop, only on routes with a weather-related alert."""
    s = trips[(trips["stop_id"].astype(str) == str(stop_id)) & trips["route_id"].astype(str).isin(routes)]
    return s.sort_values("time")[["route_id", "time", "delay_min", "vehicle"]].head(n)


# ---------------------------------------------------------------- live log (live data has no history)
def log_snapshot(snap, alerts):
    snap = {**snap, "time": pd.Timestamp(snap["time"]).floor("s")}      # one time format: whole seconds
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    f = LIVE_DIR / "weather_realtime_log.csv"
    pd.DataFrame([snap]).to_csv(f, mode="a", header=not f.exists(), index=False)
    w = alerts[alerts["weather"]]
    if len(w):
        g = LIVE_DIR / "weather_alerts_log.csv"
        w.assign(seen=snap["time"]).to_csv(g, mode="a", header=not g.exists(), index=False)


def read_log(day):
    """Logged live weather snapshots for one day (empty if the dashboard / logger was not running)."""
    f = LIVE_DIR / "weather_realtime_log.csv"
    if not f.exists():
        return pd.DataFrame()
    log = pd.read_csv(f)
    # times may be saved with or without fractions of a second; read both, skip anything unreadable
    log["time"] = pd.to_datetime(log["time"], format="mixed", errors="coerce")
    log = log.dropna(subset=["time"]).drop_duplicates("time")
    return log[log["time"].dt.normalize() == pd.Timestamp(day)].sort_values("time")


def read_alert_log(day):
    g = LIVE_DIR / "weather_alerts_log.csv"
    if not g.exists():
        return pd.DataFrame()
    a = pd.read_csv(g)
    a["seen"] = pd.to_datetime(a["seen"], format="mixed", errors="coerce")
    a = a.dropna(subset=["seen"])
    a = a[a["seen"].dt.normalize() == pd.Timestamp(day)]
    return (a.groupby("id").agg(first_seen=("seen", "min"), last_seen=("seen", "max"), routes=("routes", "first"),
                                header=("header", "first")).sort_values("first_seen").reset_index(drop=True))


# ---------------------------------------------------------------- recorded weather delays
def clean_like_model(d, with_location=True):
    """The model's cleaning (Delay Modelling v2): drop exact duplicates, records for an ENTIRE ROUTE and,
    where locations exist, records without one. The dashboard counts delays the same way the model learned them."""
    keys = [c for c in ["start", "Station", "stop_lat", "stop_lon", "Min Delay"] if c in d.columns]
    d = d.drop_duplicates(keys)
    d = d[~d["Station"].astype(str).str.strip().str.upper().eq("ENTIRE ROUTE")]
    if with_location:
        d = d[d["stop_lat"].notna() & d["stop_lon"].notna()]
    return d


def repo_weather_delays():
    """Weather delays in the project data (2015 - Sep 2026), with stop locations, cleaned as in the model."""
    import json
    js = json.load(open(ROOT / "data" / "weather_bus_delays_gdf.geojson"))
    d = pd.DataFrame([f["properties"] for f in js["features"]])
    d["Date"] = pd.to_datetime(d["Date"], format="mixed")
    d["start"] = pd.to_datetime(d["Date"].dt.strftime("%Y-%m-%d") + " " + d["Time"].astype(str), errors="coerce")
    d = d.dropna(subset=["start"])
    d = clean_like_model(d[["start", "Station", "stop_lat", "stop_lon", "Min Delay"]])
    return d.assign(source="project data")


OPEN_DATA_COPY = LIVE_DIR / "open_data_weather_delays.csv"
OPEN_DATA_COVERAGE = LIVE_DIR / "open_data_coverage.txt"     # last day in the published bus delay files
COLUMN_NAMES = {"date": "Date", "report date": "Date", "time": "Time", "location": "Station", "station": "Station",
                "code": "Code", "min delay": "Min Delay", "delay": "Min Delay", "line": "Line", "route": "Line"}


def _read_resource(res):
    raw = requests.get(res["url"], timeout=180).content
    fmt = (res.get("format") or res["url"].rsplit(".", 1)[-1]).upper()
    df = pd.read_excel(BytesIO(raw)) if fmt in ("XLSX", "XLS") else pd.read_csv(BytesIO(raw), low_memory=False)
    df.columns = [COLUMN_NAMES.get(str(c).strip().lower(), str(c).strip()) for c in df.columns]
    return df


def open_data_weather_delays():
    """
    Weather delays (code MFWEA) for 2025 onward, read straight from Toronto Open Data ("ttc-bus-delay-data"),
    and the last day the published files cover (all delay types), so a published day with no weather delay can be
    told apart from a day that isn't published yet. The TTC adds new months every so often; the dashboard picks them
    up on its own. A copy is kept in data/live/ for when the site can't be reached.
    """
    pkg = requests.get(f"{CKAN}/api/3/action/package_show", params={"id": "ttc-bus-delay-data"}, timeout=30).json()
    resources = [r for r in pkg["result"]["resources"]
                 if (r.get("format") or "").upper() in ("CSV", "XLSX", "XLS")
                 and re.search(r"202[5-9]|since", r.get("name", ""), re.I)]
    # one file per name: prefer CSV over Excel
    best = {}
    for r in resources:
        stem = re.sub(r"\.(csv|xlsx?)$", "", r.get("name", ""), flags=re.I).lower()
        if stem not in best or (r.get("format") or "").upper() == "CSV":
            best[stem] = r
    frames, covered = [], []
    for r in best.values():
        df = _read_resource(r)
        if not {"Date", "Time", "Code"} <= set(df.columns):
            continue
        covered.append(pd.to_datetime(df["Date"], errors="coerce").max())        # every delay type counts here
        df = df[df["Code"].astype(str).str.strip().str.upper().eq("MFWEA")].copy()
        date = pd.to_datetime(df["Date"], errors="coerce").dt.strftime("%Y-%m-%d")
        df["start"] = pd.to_datetime(date + " " + df["Time"].astype(str).str.slice(0, 5), errors="coerce")
        for c in ["Station", "Min Delay", "Line", "Vehicle"]:
            if c not in df.columns:
                df[c] = None
        frames.append(df[["start", "Station", "Line", "Min Delay", "Vehicle"]])
    if not covered:
        raise ValueError("no 2025+ bus delay files found on Toronto Open Data")
    covered_until = max(c for c in covered if pd.notna(c)).normalize()
    if not frames:
        frames = [pd.DataFrame(columns=["start", "Station", "Line", "Min Delay", "Vehicle"])]
    od = (pd.concat(frames).dropna(subset=["start"])
          .drop_duplicates(["start", "Station", "Line", "Vehicle"]).sort_values("start"))
    od = od.assign(source="Toronto Open Data")
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    od.to_csv(OPEN_DATA_COPY, index=False)
    OPEN_DATA_COVERAGE.write_text(f"{covered_until:%Y-%m-%d}")
    return od, covered_until


def recorded_weather_delays(include_open_data=True, max_age_hours=12):
    """
    Weather delays the TTC recorded, counted the way the model was trained:
      - every day the project data covers (2015 - Sep 2026): the project data, cleaned as in the model
        (duplicates, ENTIRE ROUTE records and records without a location removed)
      - later days: Toronto Open Data (code MFWEA), read live, with the same cleaning (Open Data has no
        coordinates, so only duplicates and ENTIRE ROUTE records can be removed there)
    Returns the delays, the last published day (a later day with no weather delay = none reported), and a status.
    """
    repo = repo_weather_delays()
    status = {"open_data": "not checked", "open_data_until": None}
    od, covered_until = None, None
    fresh = (OPEN_DATA_COPY.exists() and OPEN_DATA_COVERAGE.exists()
             and time.time() - OPEN_DATA_COPY.stat().st_mtime < max_age_hours * 3600)
    if include_open_data and fresh:                       # downloaded recently: reuse it (the TTC updates monthly)
        od = pd.read_csv(OPEN_DATA_COPY, parse_dates=["start"])
        covered_until = pd.Timestamp(OPEN_DATA_COVERAGE.read_text().strip())
        status["open_data"] = f"read {pd.Timestamp(OPEN_DATA_COPY.stat().st_mtime, unit='s', tz='UTC').tz_convert(TZ):%d %b %H:%M}"
    elif include_open_data:
        try:
            od, covered_until = open_data_weather_delays()
            status["open_data"] = "live"
        except Exception as e:
            if OPEN_DATA_COPY.exists() and OPEN_DATA_COVERAGE.exists():
                od = pd.read_csv(OPEN_DATA_COPY, parse_dates=["start"])
                covered_until = pd.Timestamp(OPEN_DATA_COVERAGE.read_text().strip())
                status["open_data"] = f"saved copy (site not reachable: {type(e).__name__})"
            else:
                status["open_data"] = f"not reachable ({type(e).__name__}); using project data"
    repo_end = repo["start"].max().normalize()
    status["project_data_until"] = repo_end
    if od is not None:
        status["open_data_until"] = covered_until
        newer = clean_like_model(od[od["start"].dt.normalize() > repo_end], with_location=False)
        rec = pd.concat([repo, newer], ignore_index=True)
        published_until = max(covered_until, repo_end)
    else:
        rec, published_until = repo, repo["start"].max().normalize()
    return rec, published_until, status
