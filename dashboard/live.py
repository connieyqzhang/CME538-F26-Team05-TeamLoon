"""
Weather-delay risk from the Open-Meteo API, using the saved model (models/delay_model.joblib).

Open-Meteo -> model inputs:
    precipitation at every rain gauge  -> rainfall_6H / 24H / 72H (city average), max_gauge_3H
    temperature_2m, dew_point_2m       -> TEMP, DEW_POINT_TEMP (city average), freezing_precip
    weather_code at Pearson            -> icing_6H (56, 57, 66, 67 = freezing drizzle / freezing rain)
    snow_depth at Pearson (m, 7 am)    -> snow_on_ground (cm)  - snow lying on the ground
    snowfall_sum at Pearson (daily cm) -> snow_yesterday       - new snow that fell yesterday

Any day from 2022 to 15 days ahead: recent and future days come from the forecast API, older days from the
Historical Forecast API (archived forecasts from the same weather models).
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
PEARSON_LAT, PEARSON_LON = 43.6772, -79.6306
ICING_CODES = [56, 57, 66, 67]
FIRST_DAY = pd.Timestamp("2022-01-05")
FORECAST_PAST_DAYS = 85          # the forecast API serves about the last 3 months
MAX_AHEAD_DAYS = 15


def today():
    return pd.Timestamp.now(tz="America/Toronto").tz_localize(None).normalize()


# ---------------------------------------------------------------- files
def load_bundle(path=ROOT / "models" / "delay_model.joblib"):
    return joblib.load(path)


def load_gauges(path=ROOT / "data" / "gauges.geojson"):
    js = json.load(open(path))
    g = pd.DataFrame([f["properties"] for f in js["features"]])[["name", "latitude", "longitude"]].dropna()
    return g.set_index("name")


# ---------------------------------------------------------------- API calls
def call_api(url, params, retries=5):
    """GET with retries for dropped connections, timeouts, rate limits and server errors. Returns a list."""
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, timeout=(15, 90))
            if r.status_code == 400:
                raise ValueError(f"Open-Meteo rejected the request: {r.text[:300]}")
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.HTTPError(f"HTTP {r.status_code}")
            js = r.json()
            return js if isinstance(js, list) else [js]
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError):
            if attempt == retries - 1:
                raise
            time.sleep(3 * 2 ** attempt)


def pick_url(start):
    """Forecast API for the last ~3 months and the future, Historical Forecast API before that."""
    return FORECAST_URL if pd.Timestamp(start) >= today() - pd.Timedelta(days=FORECAST_PAST_DAYS) else ARCHIVE_URL


def get_gauge_weather(gauges, start, end, points_per_call=10):
    """Hourly precipitation, temperature and dew point at every gauge, start..end (dates)."""
    url = pick_url(start)
    chunks = [gauges.iloc[i:i + points_per_call] for i in range(0, len(gauges), points_per_call)]

    def one(g):
        js = call_api(url, {
            "latitude": ",".join(f"{v:.5f}" for v in g["latitude"]),
            "longitude": ",".join(f"{v:.5f}" for v in g["longitude"]),
            "hourly": "precipitation,temperature_2m,dew_point_2m", "timezone": "America/Toronto",
            "start_date": f"{pd.Timestamp(start):%Y-%m-%d}", "end_date": f"{pd.Timestamp(end):%Y-%m-%d}"})
        return [pd.DataFrame(j["hourly"]).assign(name=name) for name, j in zip(g.index, js)]

    with ThreadPoolExecutor(max_workers=min(6, len(chunks))) as pool:      # requests in parallel
        frames = [f for part in pool.map(one, chunks) for f in part]
    out = pd.concat(frames, ignore_index=True)
    out["time"] = pd.to_datetime(out["time"])
    return out.drop_duplicates(["time", "name"])


def get_pearson_weather(start, end):
    """Hourly weather code and snow depth, and daily snowfall, at Toronto Pearson."""
    j = call_api(pick_url(start), {
        "latitude": PEARSON_LAT, "longitude": PEARSON_LON,
        "hourly": "weather_code,snow_depth", "daily": "snowfall_sum", "timezone": "America/Toronto",
        "start_date": f"{pd.Timestamp(start):%Y-%m-%d}", "end_date": f"{pd.Timestamp(end):%Y-%m-%d}"})[0]
    hourly, daily = pd.DataFrame(j["hourly"]), pd.DataFrame(j["daily"])
    hourly["time"], daily["time"] = pd.to_datetime(hourly["time"]), pd.to_datetime(daily["time"])
    return (hourly.drop_duplicates("time").set_index("time"),
            daily.drop_duplicates("time").set_index("time"))


# ---------------------------------------------------------------- features (same steps as Delay Modelling v2)
def api_tables(gauge_weather, pearson_hourly, pearson_daily):
    # Open-Meteo labels rain at the END of the hour; the model's gauge table labels the START -> move back 1 h
    g = gauge_weather.assign(hour=gauge_weather["time"] - pd.Timedelta(hours=1))
    rain = g.pivot_table(index="hour", columns="name", values="precipitation", dropna=False).sort_index()
    weather = (gauge_weather.groupby("time")[["temperature_2m", "dew_point_2m"]].mean()
               .rename(columns={"temperature_2m": "TEMP", "dew_point_2m": "DEW_POINT_TEMP"}))

    code = pearson_hourly["weather_code"]
    icing = code.isin(ICING_CODES).astype(float).where(code.notna())
    depth_cm = pearson_hourly["snow_depth"] * 100                       # snow depth: m -> cm
    snow_on_ground = depth_cm[depth_cm.index.hour == 7]                 # morning reading, like ECCC
    snow_on_ground.index = snow_on_ground.index.normalize()
    snowfall = pearson_daily["snowfall_sum"]                            # new snow per day (cm)
    return rain, weather, icing, snow_on_ground, snowfall


def build_features(rain, weather, icing, snow_on_ground, snowfall, features):
    hours = pd.date_range(rain.index.min(), rain.index.max(), freq="h")
    rain = rain.reindex(hours)
    city_rain = rain.mean(axis=1)

    def past(series, n):
        # total over the n hours BEFORE each hour (no leakage)
        return series.rolling(f"{n}h", min_periods=max(1, int(n * 0.75))).sum().shift(1)

    X = pd.DataFrame(index=hours)
    for n in (6, 24, 72):
        X[f"rainfall_{n}H"] = past(city_rain, n)
    X["max_gauge_3H"] = rain.max(axis=1).rolling("3h", min_periods=1).max().shift(1)
    X["TEMP"] = weather["TEMP"].reindex(hours)
    X["DEW_POINT_TEMP"] = weather["DEW_POINT_TEMP"].reindex(hours)
    X["freezing_precip"] = np.where(X["TEMP"].isna(), np.nan, ((X["TEMP"] <= 0) & (X["rainfall_6H"] > 0)).astype(float))
    X["hour_sin"] = np.sin(2 * np.pi * hours.hour / 24)
    X["hour_cos"] = np.cos(2 * np.pi * hours.hour / 24)
    X["era_2025"] = (hours >= "2025-01-01").astype(int)
    days = hours.normalize()
    X["snow_on_ground"] = snow_on_ground.reindex(days).to_numpy()
    X["snow_yesterday"] = snowfall.reindex(days - pd.Timedelta(days=1)).to_numpy()
    X["icing_6H"] = icing.reindex(hours).shift(1).rolling(6, min_periods=1).max()
    # for display only, not model inputs
    X["rain_this_hour"] = city_rain
    X["snow_today"] = snowfall.reindex(days).to_numpy()
    X["icing_now"] = icing.reindex(hours)
    return X[list(features) + ["rain_this_hour", "snow_today", "icing_now"]]


# ---------------------------------------------------------------- prediction
def predict_days(bundle, gauges, first_day, last_day):
    """Hourly risk for every hour from first_day 00:00 to last_day 23:00, with the inputs behind it."""
    first_day, last_day = pd.Timestamp(first_day).normalize(), pd.Timestamp(last_day).normalize()
    start = first_day - pd.Timedelta(days=4)            # 72 h rain total and yesterday's snowfall need history
    with ThreadPoolExecutor(max_workers=2) as pool:                        # gauges and Pearson at the same time
        f_gauges = pool.submit(get_gauge_weather, gauges, start, last_day)
        f_pearson = pool.submit(get_pearson_weather, start, last_day)
        gw, (ph, pdaily) = f_gauges.result(), f_pearson.result()
    X = build_features(*api_tables(gw, ph, pdaily), bundle["features"])
    X = X[(X.index >= first_day) & (X.index < last_day + pd.Timedelta(days=1))]
    inputs = X[bundle["features"]].drop(columns=["hour_sin", "hour_cos", "era_2025"])
    X = X[inputs.notna().any(axis=1)]
    out = X.copy()
    out["risk"] = bundle["model"].predict_proba(X[bundle["features"]])[:, 1]
    return out


def level(risk, low, high):
    """Low / Medium / High for a risk score."""
    return np.where(risk >= high, "High", np.where(risk >= low, "Medium", "Low"))


def daily_summary(hourly, low, high, alert_at):
    g = hourly.groupby(hourly.index.normalize())
    d = pd.DataFrame({
        "risk": g["risk"].max(),
        "peak_hour": g["risk"].idxmax(),
        "hours_alert": g["risk"].apply(lambda r: int((r >= alert_at).sum())),
        "min_temp": g["TEMP"].min(),
        "max_temp": g["TEMP"].max(),
        "rain_mm": g["rain_this_hour"].sum(min_count=1),
        "snow_on_ground": g["snow_on_ground"].first(),
        "snow_today": g["snow_today"].first(),
        "icing_hours": g["icing_now"].sum(min_count=1),
    })
    d["level"] = level(d["risk"], low, high)
    return d
